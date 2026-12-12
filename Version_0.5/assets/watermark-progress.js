(() => {
    const form = document.getElementById("watermark-form");
    if (!form || !window.XMLHttpRequest || !window.FormData || !window.fetch ||
        !window.AbortController || !window.crypto?.getRandomValues) {
        return;
    }

    const input = document.getElementById("user-file");
    const submit = form.querySelector('button[type="submit"]');
    const panel = document.getElementById("watermark-progress");
    const label = document.getElementById("watermark-progress-label");
    const bar = document.getElementById("watermark-progress-bar");
    const percent = document.getElementById("watermark-progress-percent");
    const message = document.getElementById("watermark-progress-message");
    const announcement = document.getElementById("watermark-announcement");
    const error = document.getElementById("watermark-error");
    const result = document.getElementById("watermark-result");
    const download = document.getElementById("watermark-download");
    const statusPlaceholder = "00000000000000000000000000000000";
    const pollInterval = 500;
    let activeJob = null;

    function displayProgress(value, description) {
        if (Number.isFinite(value)) {
            bar.value = Math.max(0, Math.min(100, Math.floor(value)));
            percent.textContent = `${bar.value}%`;
        } else {
            bar.removeAttribute("value");
            percent.textContent = "";
        }
        message.textContent = description;
    }

    function beginWatermarking(job) {
        if (activeJob !== job || job.processing) {
            return;
        }
        job.processing = true;
        label.textContent = "Watermark progress";
        displayProgress(null, "Applying watermark…");
        announcement.textContent = "Applying watermark.";
    }

    async function pollStatus(job) {
        try {
            const response = await fetch(job.statusUrl, {
                cache: "no-store",
                signal: job.polls.signal,
            });
            // The job may not exist yet while Flask is reading the upload.
            if (response.ok) {
                const progress = await response.json();
                if (activeJob === job && Number.isFinite(progress.percent) &&
                    typeof progress.message === "string") {
                    beginWatermarking(job);
                    displayProgress(progress.percent, progress.message);
                }
            }
        } catch {
            // The upload request supplies the final result even if a status check fails.
        } finally {
            if (activeJob === job) {
                job.pollTimer = window.setTimeout(() => pollStatus(job), pollInterval);
            }
        }
    }

    function finish(job) {
        if (activeJob !== job) {
            return false;
        }
        activeJob = null;
        window.clearTimeout(job.pollTimer);
        job.polls.abort();
        input.disabled = false;
        submit.disabled = false;
        return true;
    }

    function fail(job, detail) {
        if (finish(job)) {
            panel.hidden = true;
            announcement.textContent = "";
            error.textContent = detail;
        }
    }

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        if (activeJob) {
            return;
        }
        const jobId = Array.from(window.crypto.getRandomValues(new Uint8Array(16)), (byte) =>
            byte.toString(16).padStart(2, "0")).join("");
        const job = {
            statusUrl: form.dataset.statusUrl.replace(statusPlaceholder, jobId),
            polls: new AbortController(),
            pollTimer: null,
            processing: false,
        };
        const request = new XMLHttpRequest();
        const data = new FormData(form);

        activeJob = job;
        error.textContent = "";
        result.hidden = true;
        download.removeAttribute("href");
        input.disabled = true;
        submit.disabled = true;
        panel.hidden = false;
        label.textContent = "Upload progress";
        displayProgress(null, "Uploading file…");
        announcement.textContent = "Uploading file.";

        if (request.upload) {
            request.upload.addEventListener("progress", (update) => {
                if (activeJob === job && !job.processing && update.lengthComputable && update.total) {
                    displayProgress(100 * update.loaded / update.total, "Uploading file…");
                }
            });
            request.upload.addEventListener("load", () => beginWatermarking(job));
        }
        request.addEventListener("load", () => {
            const payload = request.response;
            if (request.status === 200 && typeof payload?.download_url === "string" &&
                payload.download_url) {
                if (finish(job)) {
                    label.textContent = "Watermark progress";
                    displayProgress(100, "Watermark added. Your file is ready to download.");
                    announcement.textContent = message.textContent;
                    download.href = payload.download_url;
                    result.hidden = false;
                }
                return;
            }
            const fallback = request.status === 413 ?
                "The file is too large to upload." : "The file could not be watermarked. Try again.";
            fail(job, typeof payload?.message === "string" && payload.message ? payload.message : fallback);
        });
        request.addEventListener("error", () => fail(job, "Connection lost while processing the file. Try again."));
        request.addEventListener("abort", () => fail(job, "The request was interrupted. Try again."));

        try {
            request.open("POST", form.action);
            request.responseType = "json";
            request.setRequestHeader("X-Watermark-Job", jobId);
            request.send(data);
            job.pollTimer = window.setTimeout(() => pollStatus(job), pollInterval);
        } catch {
            fail(job, "The upload could not start. Try again.");
        }
    });
})();
