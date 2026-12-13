#!/usr/bin/env bash
# Standalone hosted-test launcher. Requires Bash 3.2+, curl, and jq 1.6+.
# No Python, backend checkout, local server, or nonstandard shell module.
set -Eeuo pipefail

AIMARK='http://aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com'
PEER_SYSTEM='https://watermarking-photos.yawvjzrj1m7q6.us-east-2.cs.amazonlightsail.com/system'
mode=self
tester_url=''
target_url=''
profile=''
output_directory=''
resume=''
timeout_seconds=660
saw_mode=0
saw_tester=0
saw_target=0
saw_profile=0
saw_output=0
request_number=0
artifact_directory=''
context_file=''

usage() {
    cat <<'HELP'
Usage: bash run-hosted-tests.sh [OPTIONS]

  --mode self|companion|reverse|custom|all   Default: self.
  --tester-url URL       Required for reverse/custom; confirmed runner base.
  --target-url URL       Required for custom. Presets fix their target.
  --profile NAME         Optional for reverse/custom; never silently ignored.
  --output-directory DIR New directory; default: unique timestamp under CWD.
  --resume CONTEXT_JSON  GET-only recovery for a saved course-API session.
  --timeout-seconds N    Run HTTP timeout and later GET polling budget, 1..3600;
                        default: 660. Schema/setup requests allow at most 30s.
  --help                Show this help without contacting a service.

Examples:
  bash run-hosted-tests.sh --mode self
  bash run-hosted-tests.sh --mode companion
  bash run-hosted-tests.sh --mode all
  bash run-hosted-tests.sh --mode reverse --tester-url https://CONFIRMED-RUNNER
  bash run-hosted-tests.sh --mode custom --tester-url https://RUNNER --target-url https://SYSTEM
  bash run-hosted-tests.sh --resume ./saved-run/session.json

Requires Bash, curl, jq; no Python/source checkout. stdout is the final JSON;
diagnostics use stderr. Exit 0: pass; 1: API fail/error/skip or failed all-suite;
2: usage, transport, protocol, or server runner error. Mode all respects its
combined suite's successful verdict, which may include intentional skips.
POST requests are sent once and redirects are never followed. Resume sends
GET requests only. Presets reject URL/profile overrides; use custom instead.
All-suite POST /tester/run-all streams one terminal JSON object. If its response
is lost before an ID arrives, automatic resume is unavailable: never retry its
POST as recovery. Preserve the saved body/context and inspect the hosted run.
HELP
}

die() {
    printf '%s\n' "$*" >&2
    if command -v jq >/dev/null 2>&1; then
        jq -n --arg error "$*" --arg folder "$artifact_directory" --arg context "$context_file" \
            '{ok:false,error:$error,output_directory:$folder,context_file:$context}'
    fi
    exit 2
}

unexpected() {
    local code=$?
    trap - ERR
    die "Local command failed (exit $code). Saved responses remain in ${artifact_directory:-the chosen output directory}."
}
trap unexpected ERR

need_value() { [[ $# -ge 2 && -n $2 ]] || die "Missing value after $1."; }
while (( $# )); do
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --mode) need_value "$@"; mode=$2; saw_mode=1; shift 2 ;;
        --tester-url) need_value "$@"; tester_url=$2; saw_tester=1; shift 2 ;;
        --target-url) need_value "$@"; target_url=$2; saw_target=1; shift 2 ;;
        --profile) need_value "$@"; profile=$2; saw_profile=1; shift 2 ;;
        --output-directory) need_value "$@"; output_directory=$2; saw_output=1; shift 2 ;;
        --resume) need_value "$@"; resume=$2; shift 2 ;;
        --timeout-seconds) need_value "$@"; timeout_seconds=$2; shift 2 ;;
        *) die "Unknown option: $1. Use --help." ;;
    esac
done

command -v curl >/dev/null 2>&1 || die 'curl is required.'
command -v jq >/dev/null 2>&1 || die 'jq 1.6 or newer is required.'
[[ $timeout_seconds =~ ^[0-9]{1,4}$ ]] || die '--timeout-seconds must be an integer from 1 through 3600.'
timeout_seconds=$((10#$timeout_seconds))
(( timeout_seconds >= 1 && timeout_seconds <= 3600 )) || die '--timeout-seconds must be from 1 through 3600.'
case "$mode" in self|companion|reverse|custom|all) ;; *) die 'Unknown mode; use --help.' ;; esac

# Keep URL prefixes; normalize only scheme/host/default port and final slashes.
# URL syntax is deliberately checked without resolving or contacting its host.
normalize_url() {
    local url=$1 scheme authority path host port default_port lower
    [[ $url != *[[:space:]]* && $url != *\\* && $url != *'?'* && $url != *'#'* ]] || return 1
    [[ $url =~ ^([Hh][Tt][Tt][Pp][Ss]?)://([^/]+)(/.*)?$ ]] || return 1
    scheme=$(printf '%s' "${BASH_REMATCH[1]}" | tr '[:upper:]' '[:lower:]')
    authority=${BASH_REMATCH[2]}
    path=${BASH_REMATCH[3]:-}
    [[ $authority != *@* ]] || return 1
    authority=$(printf '%s' "$authority" | tr '[:upper:]' '[:lower:]')
    if [[ $authority =~ ^\[([0-9a-f:]+)\](:([0-9]+))?$ ]]; then
        host=${BASH_REMATCH[1]}; port=${BASH_REMATCH[3]:-}
    elif [[ $authority =~ ^([a-z0-9._-]+)(:([0-9]+))?$ ]]; then
        host=${BASH_REMATCH[1]}; port=${BASH_REMATCH[3]:-}
    else
        return 1
    fi
    host=${host%.}
    case "$host" in localhost|*.localhost|127.*|0.0.0.0|::|::1) return 1 ;; esac
    default_port=80; [[ $scheme != https ]] || default_port=443
    if [[ -n $port ]]; then
        [[ $port =~ ^[0-9]{1,5}$ ]] || return 1
        port=$((10#$port)); (( port >= 1 && port <= 65535 )) || return 1
    else
        port=$default_port
    fi
    while [[ $path == */ ]]; do path=${path%/}; done
    case "/$path/" in */./*|*/../*) return 1 ;; esac
    lower=$(printf '%s' "$path" | tr '[:upper:]' '[:lower:]')
    [[ ! $lower =~ %(0[0-9a-f]|1[0-9a-f]|20|7f|5c|2e) ]] || return 1
    if [[ $host == *:* ]]; then authority="[$host]"; else authority=$host; fi
    if (( port != default_port )); then authority="$authority:$port"; fi
    printf '%s://%s%s\n' "$scheme" "$authority" "$path"
}

fresh_output() {
    if [[ -z $output_directory ]]; then
        output_directory="hosted-test-$(date -u +%Y%m%dT%H%M%SZ)-$$-$RANDOM"
    fi
    [[ ! -e $output_directory && ! -L $output_directory ]] || die 'Output directory already exists; use --resume for recovery.'
    mkdir -p -- "$(dirname -- "$output_directory")" || die 'Cannot create output parent directory.'
    mkdir -- "$output_directory" || die 'Cannot create a new output directory.'
    artifact_directory=$(CDPATH= cd -- "$output_directory" && pwd -P)
    printf 'Saved data: %s\n' "$artifact_directory" >&2
}

# Each request preserves raw headers/body/stderr plus JSON metadata. No -L,
# --retry, or curl redirect handling is used. Only explicit GET loops retry.
http_request() {
    local label=$1 method=$2 url=$3 seconds=$4 body_file=${5:-} rc=0
    request_number=$((request_number + 1))
    response_prefix="$artifact_directory/http-$request_tag-$request_number-$label"
    response_file="$response_prefix.body"
    response_status='000'
    [[ ! -e $response_file ]] || die 'Refusing to overwrite an existing response file.'
    local arguments=(--disable --globoff --silent --show-error --connect-timeout 10 --max-time "$seconds"
        --proto '=http,https' --request "$method" --header 'Accept: application/json'
        --header 'Accept-Encoding: identity' --dump-header "$response_prefix.headers.txt"
        --output "$response_file" --stderr "$response_prefix.stderr.txt" --write-out '%{http_code}')
    if [[ -n $body_file ]]; then
        arguments+=(--header 'Content-Type: application/json' --data-binary "@$body_file")
    fi
    response_status=$(curl "${arguments[@]}" "$url") || rc=$?
    response_curl_exit=$rc
    [[ $response_status =~ ^[0-9]{3}$ ]] || response_status=000
    jq -n --arg method "$method" --arg url "$url" --arg status "$response_status" \
        --arg body "$response_file" --arg headers "$response_prefix.headers.txt" \
        --arg stderr "$response_prefix.stderr.txt" --argjson curl_exit "$rc" \
        '{method:$method,url:$url,status:($status|tonumber),curl_exit:$curl_exit,body_file:$body,headers_file:$headers,stderr_file:$stderr}' \
        > "$response_prefix.http.json"
    printf '%s: HTTP %s; curl exit %s\n' "$label" "$response_status" "$rc" >&2
}

require_status() {
    [[ $response_curl_exit -eq 0 && $response_status == "$1" ]] || die "$2: expected HTTP $1, got $response_status/curl $response_curl_exit. Inspect $response_file."
}
require_object() { jq -se 'length==1 and (.[0]|type=="object")' "$1" >/dev/null || die "Expected one JSON object: $1."; }

request_tag="$(date -u +%Y%m%dT%H%M%SZ)-$$"
if [[ -n $resume ]]; then
    (( saw_mode == 0 && saw_tester == 0 && saw_target == 0 && saw_profile == 0 && saw_output == 0 )) || die 'Use --resume alone, optionally with --timeout-seconds; saved settings are used.'
    [[ -f $resume ]] || die 'The resume context file does not exist.'
    artifact_directory=$(CDPATH= cd -- "$(dirname -- "$resume")" && pwd -P)
    context_file="$artifact_directory/$(basename -- "$resume")"
    jq -e '.format=="aimark-hosted-session-v1" and (.mode|IN("self","companion","reverse","custom")) and
        (.tester_url|type=="string") and (.target_url|type=="string") and
        (.profile==null or (.profile|type=="string")) and
        (.session_id|type=="string" and length>0 and length<=200 and test("\\S"))' \
        "$context_file" >/dev/null || die 'Invalid saved course-API context; all-suite resume is not supported.'
    mode=$(jq -r '.mode' "$context_file")
    tester_url=$(jq -r '.tester_url' "$context_file")
    target_url=$(jq -r '.target_url' "$context_file")
    profile=$(jq -r '.profile // ""' "$context_file")
    session_id=$(jq -r '.session_id' "$context_file")
    tester_url=$(normalize_url "$tester_url") || die 'Saved tester base is invalid or local.'
    target_url=$(normalize_url "$target_url") || die 'Saved system base is invalid or local.'
else
    case "$mode" in
        self|companion|all)
            (( saw_tester == 0 && saw_target == 0 && saw_profile == 0 )) || die 'Presets fix URLs/profile; use --mode custom for overrides.'
            tester_url="$AIMARK/tester"; target_url="$AIMARK/system"
            case "$mode" in self) profile=text-v1 ;; companion) target_url=$PEER_SYSTEM; profile=companion-survey-v1 ;; esac
            ;;
        reverse)
            (( saw_tester == 1 && saw_target == 0 )) || die 'Reverse requires a confirmed --tester-url; its target is AIMArk /system.'
            target_url="$AIMARK/system"
            ;;
        custom) (( saw_tester == 1 && saw_target == 1 )) || die 'Custom requires both --tester-url and --target-url.' ;;
    esac
    tester_url=$(normalize_url "$tester_url") || die 'Invalid tester base: use a public HTTP(S) base without credentials/query/fragment/dot components.'
    target_url=$(normalize_url "$target_url") || die 'Invalid system base: use a public HTTP(S) base without credentials/query/fragment/dot components.'
    if [[ $mode == reverse ]]; then
        runner_authority=${tester_url#*://}; runner_authority=${runner_authority%%/*}
        runner_host=${runner_authority%%:*}
        runner_path=${tester_url#*://}; runner_path=${runner_path#"$runner_authority"}
        if [[ $runner_host == 'aimark-env.eba-vhpawqa3.us-east-2.elasticbeanstalk.com' ||
            ( $runner_host == 'watermarking-photos.yawvjzrj1m7q6.us-east-2.cs.amazonlightsail.com' && $runner_path == /system ) ]]; then
            die 'Reverse requires the confirmed companion runner, not AIMArk itself or the known companion system base.'
        fi
    fi
    fresh_output
    if [[ $mode == all ]]; then
        context_file="$artifact_directory/all-context.json"
        jq -n --arg tester "$tester_url" '{format:"aimark-hosted-all-v1",mode:"all",tester_url:$tester,post_attempted:true}' > "$context_file"
        (set -o noclobber; : > "$artifact_directory/run-post-attempted.txt") || die 'An all-suite POST was already attempted.'
        http_request run-all POST "$tester_url/run-all" "$timeout_seconds"
        require_status 200 'Combined suite response was lost/failed; POST was not retried and the run may continue'
        require_object "$response_file"
        jq . "$response_file" > "$artifact_directory/report.json"
        jq -e '.mode=="all" and (.id|type=="string" and test("^[0-9a-f]{32}$")) and
            (.message|type=="string" and test("\\S")) and (.status|IN("passed","failed","error"))' \
            "$artifact_directory/report.json" >/dev/null || die 'Not a terminal combined-suite report.'
        all_status=$(jq -r '.status' "$artifact_directory/report.json")
        if [[ $all_status == error ]]; then jq . "$artifact_directory/report.json"; exit 2; fi
        jq -e 'def nonnegative_integer: type=="number" and .>=0 and floor==.;
            (.report|type=="object") and (.report.successful|type=="boolean") and
            (.report.tests_run|nonnegative_integer and .>0) and
            (.report.failures|nonnegative_integer) and (.report.errors|nonnegative_integer) and
            (if .status=="passed" then .report.successful==true and .report.failures==0 and .report.errors==0 else true end)' \
            "$artifact_directory/report.json" >/dev/null || die 'Invalid or inconsistent combined-suite report.'
        jq . "$artifact_directory/report.json"
        [[ $all_status != passed ]] || exit 0
        exit 1
    fi
    if [[ -n $profile ]]; then
        http_request schema GET "$tester_url/openapi.json" 30
        require_status 200 'Cannot confirm the requested profile'
        require_object "$response_file"
        jq -e --arg profile "$profile" '.paths["/test/setup"].post.requestBody.content["application/json"].schema.properties.profile.enum as $p |
            ($p|type=="array") and ($p|index($profile)!=null)' "$response_file" >/dev/null || die 'Deployed tester does not advertise the requested profile; no setup was sent.'
    fi
    setup_request="$artifact_directory/setup-request.json"
    jq -n --arg target "$target_url" --arg profile "$profile" '{target_url:$target} + (if $profile=="" then {} else {profile:$profile} end)' > "$setup_request"
    http_request setup POST "$tester_url/test/setup" 30 "$setup_request"
    require_status 201 'Setup did not prepare a session; no run was sent'
    require_object "$response_file"
    session_id=$(jq -er '.session_id | select(type=="string" and length>0 and length<=200 and test("\\S"))' "$response_file") || die 'Setup did not return a valid session_id.'
    context_file="$artifact_directory/session.json"
    jq -n --arg mode "$mode" --arg tester "$tester_url" --arg target "$target_url" \
        --arg profile "$profile" --arg id "$session_id" \
        '{format:"aimark-hosted-session-v1",mode:$mode,tester_url:$tester,target_url:$target,profile:$profile,session_id:$id}' > "$context_file"
    jq -n --arg id "$session_id" '{session_id:$id}' > "$artifact_directory/run-request.json"
    # Persist context and the marker BEFORE POST. Resume never sends a POST.
    (set -o noclobber; : > "$artifact_directory/run-post-attempted.txt") || die 'Run was already attempted; use --resume.'
    http_request run POST "$tester_url/test/run" "$timeout_seconds" "$artifact_directory/run-request.json"
    if [[ $response_status != 200 || $response_curl_exit -ne 0 ]]; then
        printf 'Run response unavailable; retrieving the same session report with GET only.\n' >&2
    fi
fi

printf 'GET-only recovery context: %s\n' "$context_file" >&2
query_id=$(jq -rn --arg id "$session_id" '$id|@uri')
deadline=$((SECONDS + timeout_seconds))
while true; do
    remaining=$((deadline - SECONDS))
    (( remaining > 0 )) || die "Report deadline exceeded; retain $context_file and use --resume later."
    seconds=$remaining; (( seconds <= 30 )) || seconds=30
    http_request report GET "$tester_url/test/report?session_id=$query_id" "$seconds"
    if [[ $response_curl_exit -eq 0 && $response_status == 200 ]]; then
        require_object "$response_file"
        jq . "$response_file" > "$artifact_directory/report.json"
        break
    fi
    if [[ $response_curl_exit -eq 0 && $response_status != 409 && $response_status != 000 && $response_status -lt 500 ]]; then
        die "Report HTTP $response_status; retain the saved session instead of repeating POST."
    fi
    remaining=$((deadline - SECONDS)); (( remaining > 0 )) || continue
    if (( remaining > 2 )); then sleep 2; else sleep "$remaining"; fi
done

# Validate identity and contract before assigning a pass/failure exit status.
reported_target=$(jq -er '.target_url|select(type=="string")' "$artifact_directory/report.json") || die 'Report has no target_url string.'
reported_target=$(normalize_url "$reported_target") || die 'Report target_url is not a valid public base.'
[[ $reported_target == "$target_url" ]] || die 'Report target does not match the saved requested system.'
jq -e --arg id "$session_id" --arg profile "$profile" '
    def nonempty: type=="string" and test("\\S");
    def integer: type=="number" and floor==.;
    def measure: type=="object" and (.basis|nonempty) and has("covered") and has("total") and
        ((.covered==null and .total==null) or
         ((.covered|integer) and (.total|integer) and .covered>=0 and .total>=.covered));
    .session_id==$id and
    ($profile=="" or .profile==$profile) and
    (.results|type=="array" and length>0) and
    all(.results[]; type=="object" and (.test_id|nonempty) and (.message|nonempty) and
        (.outcome|IN("pass","fail","error","skip")) and
        (if .outcome=="error" then (.source|IN("tester","system","communication","unknown")) else true end)) and
    ((.results|map(.test_id)|length)==(.results|map(.test_id)|unique|length)) and
    (.coverage.code|measure) and (.coverage.component|measure) and (.coverage.system|measure)
    ' "$artifact_directory/report.json" >/dev/null || die 'Report has a mismatched session/target/profile, invalid cases, or invalid coverage. Original JSON was saved.'

jq . "$artifact_directory/report.json"
printf 'Report: %s/report.json\n' "$artifact_directory" >&2
if jq -e 'all(.results[]; .outcome=="pass")' "$artifact_directory/report.json" >/dev/null; then exit 0; fi
printf 'Suite completed with failed, errored, or skipped cases.\n' >&2
exit 1
