
"use strict";

// ============================================================
// Configuration
// ============================================================

const CONFIG = {
    apiBase: "http://localhost:8000",
    wsBase: "ws://localhost:8000",

    frameRate: 10,
    jpegQuality: 0.75,
    maxFrameWidth: 960,

    cameraSource: "webcam",
    cameraView: "side",

    protocolVersion: "1.0",

    websocketTimeout: 10000,
    summaryTimeout: 3000,
    maxBufferedBytes: 4 * 1024 * 1024
};

// ============================================================
// DOM
// ============================================================

const $ = (id) => document.getElementById(id);

const ui = {
    camera: $("camera"),
    overlay: $("overlay"),
    cameraMessage: $("cameraMessage"),

    connectionDot: $("connectionDot"),
    connectionStatus: $("connectionStatus"),

    startCamera: $("startCamera"),
    startAnalysis: $("startAnalysis"),
    stopAnalysis: $("stopAnalysis"),
    stopCamera: $("stopCamera"),

    reps: $("reps"),
    score: $("score"),
    arm: $("arm"),
    confidence: $("confidence"),

    cameraFps: $("cameraFps"),
    processingFps: $("processingFps"),
    latency: $("latency"),
    framesSent: $("framesSent"),

    formStatus: $("formStatus"),
    errors: $("errors"),
    feedback: $("feedback"),

    elbowAngle: $("elbowAngle"),
    shoulderAngle: $("shoulderAngle"),
    torsoAngle: $("torsoAngle"),

    toggleDebug: $("toggleDebug"),
    debugOutput: $("debugOutput")
};

// ============================================================
// State
// ============================================================

let cameraStream = null;
let socket = null;
let sessionId = null;

let frameTimer = null;
let metricsTimer = null;
let cameraMetricsInterval = null;

let analysisActive = false;
let stopInProgress = false;

let framesSent = 0;
let resultsReceived = 0;

let lastResultsReceived = 0;

let cameraFps = 0;
let processingFps = 0;

let previousVideoFrames = 0;
let lastResult = null;

let summaryResolver = null;

const frameCanvas = document.createElement("canvas");

const frameContext = frameCanvas.getContext("2d", {
    alpha: false
});

// ============================================================
// UI helpers
// ============================================================

function setText(element, value) {
    if (element) {
        element.textContent = String(value);
    }
}

function setConnection(status, connected = false) {
    setText(ui.connectionStatus, status);

    if (ui.connectionDot) {
        ui.connectionDot.style.backgroundColor =
            connected ? "#22c55e" : "#ef4444";
    }
}

function setButtons() {
    const cameraReady = !!cameraStream;
    const hasSocket = !!socket;

    if (ui.startCamera) {
        ui.startCamera.disabled = cameraReady;
    }

    if (ui.startAnalysis) {
        ui.startAnalysis.disabled =
            !cameraReady || analysisActive || hasSocket;
    }

    if (ui.stopAnalysis) {
        ui.stopAnalysis.disabled =
            !analysisActive && !hasSocket;
    }

    if (ui.stopCamera) {
        ui.stopCamera.disabled =
            !cameraReady || analysisActive || hasSocket;
    }
}

function debug(message, data = null) {
    const time = new Date().toLocaleTimeString();

    let output = `[${time}] ${message}`;

    if (data !== null) {
        try {
            output += "\n" + JSON.stringify(data, null, 2);
        } catch {
            output += "\n[Unable to display debug data]";
        }
    }

    console.log(output);

    if (ui.debugOutput) {
        ui.debugOutput.textContent =
            (output + "\n\n" + ui.debugOutput.textContent)
                .slice(0, 12000);
    }
}

function showError(message) {
    setText(ui.formStatus, "Error");
    setText(ui.feedback, message);

    debug("ERROR: " + message);
}

function requireElements() {
    const required = [
        "camera",
        "startCamera",
        "startAnalysis",
        "stopAnalysis",
        "stopCamera"
    ];

    const missing = required.filter(id => !$(id));

    if (missing.length > 0) {
        throw new Error(
            "Missing HTML elements: " + missing.join(", ")
        );
    }
}

// ============================================================
// Camera
// ============================================================

async function startCamera() {
    if (cameraStream) return;

    try {
        if (!navigator.mediaDevices?.getUserMedia) {
            throw new Error(
                "Camera API unavailable. Open the website using localhost or HTTPS."
            );
        }

        setText(ui.formStatus, "Starting camera...");
        setText(ui.feedback, "Waiting for camera permission...");

        const stream = await navigator.mediaDevices.getUserMedia({
            video: {
                width: { ideal: 1280 },
                height: { ideal: 720 },
                facingMode: "user"
            },
            audio: false
        });

        cameraStream = stream;
        ui.camera.srcObject = stream;

        // Handle metadata whether it has already loaded or not.
        if (ui.camera.readyState < HTMLMediaElement.HAVE_METADATA) {
            await new Promise((resolve, reject) => {
                const onLoaded = () => {
                    cleanup();
                    resolve();
                };

                const onError = () => {
                    cleanup();
                    reject(new Error("Could not load camera video."));
                };

                const cleanup = () => {
                    ui.camera.removeEventListener(
                        "loadedmetadata",
                        onLoaded
                    );

                    ui.camera.removeEventListener(
                        "error",
                        onError
                    );
                };

                ui.camera.addEventListener(
                    "loadedmetadata",
                    onLoaded,
                    { once: true }
                );

                ui.camera.addEventListener(
                    "error",
                    onError,
                    { once: true }
                );
            });
        }

        await ui.camera.play();

        if (ui.cameraMessage) {
            ui.cameraMessage.style.display = "none";
        }

        setText(ui.formStatus, "Camera ready");
        setText(ui.feedback, "You can now start the analysis.");

        setButtons();
        startCameraMetrics();

        // Handle camera disconnection.
        stream.getVideoTracks().forEach(track => {
            track.addEventListener("ended", () => {
                if (cameraStream !== stream) return;

                cameraStream = null;

                stopCameraMetrics();
                setButtons();

                if (analysisActive || socket) {
                    showError("Camera disconnected during analysis.");
                    stopAnalysis();
                } else {
                    setText(ui.formStatus, "Camera disconnected");
                    setText(ui.feedback, "Start the camera again.");
                }
            });
        });

        debug("Camera started", {
            width: ui.camera.videoWidth,
            height: ui.camera.videoHeight,
            device: stream.getVideoTracks()[0]?.label ?? "Unknown"
        });

    } catch (error) {
        if (cameraStream) {
            cameraStream.getTracks().forEach(track => track.stop());
        }

        cameraStream = null;

        setButtons();
        showError("Camera error: " + error.message);
    }
}

function stopCamera() {
    if (analysisActive || socket) {
        showError("Stop the analysis before stopping the camera.");
        return;
    }

    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
        cameraStream = null;
    }

    if (ui.camera) {
        ui.camera.pause();
        ui.camera.srcObject = null;
    }

    if (ui.cameraMessage) {
        ui.cameraMessage.style.display = "flex";
        setText(ui.cameraMessage, "Camera not started");
    }

    stopCameraMetrics();

    setText(ui.formStatus, "Camera stopped");
    setText(ui.feedback, "Start the camera when you are ready.");

    setButtons();

    debug("Camera stopped");
}

// ============================================================
// Camera FPS
// ============================================================

function startCameraMetrics() {
    stopCameraMetrics();

    previousVideoFrames = 0;

    cameraMetricsInterval = setInterval(() => {
        if (!ui.camera || ui.camera.paused) return;

        let currentFrames = 0;

        if (
            typeof ui.camera.getVideoPlaybackQuality === "function"
        ) {
            currentFrames =
                ui.camera.getVideoPlaybackQuality().totalVideoFrames;
        } else if (
            typeof ui.camera.webkitDecodedFrameCount === "number"
        ) {
            currentFrames = ui.camera.webkitDecodedFrameCount;
        }

        if (previousVideoFrames > 0 && currentFrames >= previousVideoFrames) {
            cameraFps = currentFrames - previousVideoFrames;

            setText(
                ui.cameraFps,
                Math.round(cameraFps)
            );
        }

        previousVideoFrames = currentFrames;
    }, 1000);
}

function stopCameraMetrics() {
    if (cameraMetricsInterval) {
        clearInterval(cameraMetricsInterval);
        cameraMetricsInterval = null;
    }

    cameraFps = 0;
    previousVideoFrames = 0;

    setText(ui.cameraFps, "0");
}

// ============================================================
// REST: Create session
// ============================================================

async function createSession() {
    debug("Creating analysis session...");

    let response;

    try {
        response = await fetch(
            `${CONFIG.apiBase}/api/v1/sessions`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    exercise: "biceps_curl",
                    camera: {
                        source: CONFIG.cameraSource,
                        view: CONFIG.cameraView
                    }
                })
            }
        );
    } catch (error) {
        throw new Error(
            "Cannot reach the API server. Check that FastAPI is running " +
            "on port 8000 and that CORS allows http://localhost:8080. " +
            error.message
        );
    }

    const responseText = await response.text();

    let data;

    try {
        data = responseText ? JSON.parse(responseText) : {};
    } catch {
        throw new Error(
            "Invalid session response: " + responseText
        );
    }

    if (!response.ok) {
        throw new Error(
            `Session creation failed (${response.status}): ` +
            (data.detail || responseText || "Unknown API error")
        );
    }

    sessionId =
        data.session_id ??
        data.id ??
        data.session?.session_id ??
        data.session?.id;

    if (!sessionId) {
        debug("Unexpected session response", data);

        throw new Error(
            "The API response did not contain a session ID. " +
            "Check the API response in the debug panel."
        );
    }

    debug("Session created", data);

    return sessionId;
}

// ============================================================
// WebSocket connection
// ============================================================

function connectWebSocket(url) {
    return new Promise((resolve, reject) => {
        let opened = false;

        const ws = new WebSocket(url);

        socket = ws;

        const timeout = setTimeout(() => {
            if (!opened) {
                reject(
                    new Error("WebSocket connection timed out.")
                );

                ws.close();
            }
        }, CONFIG.websocketTimeout);

        ws.onopen = () => {
            opened = true;
            clearTimeout(timeout);

            try {
                ws.send(JSON.stringify({
                    type: "start",
                    protocol_version: CONFIG.protocolVersion,
                    exercise: "biceps_curl",
                    camera: {
                        source: CONFIG.cameraSource,
                        view: CONFIG.cameraView
                    }
                }));

                analysisActive = true;

                setConnection("Connected", true);

                setText(ui.formStatus, "Calibrating...");
                setText(ui.feedback, "Waiting for pose detection...");

                setButtons();

                startFrameLoop();
                startPerformanceMetrics();

                debug("WebSocket connected");
                debug("Analysis started");

                resolve(ws);

            } catch (error) {
                clearTimeout(timeout);
                reject(error);
            }
        };

        ws.onmessage = event => {
            handleServerMessage(event.data);
        };

        ws.onerror = () => {
            debug("WebSocket error", {
                message: "Check the API server and WebSocket endpoint."
            });

            if (!opened) {
                clearTimeout(timeout);

                reject(
                    new Error(
                        "WebSocket connection failed. Check the API server, endpoint and origin settings."
                    )
                );
            }
        };

        ws.onclose = event => {
            clearTimeout(timeout);

            debug("WebSocket closed", {
                code: event.code,
                reason: event.reason || "No reason provided"
            });

            stopFrameLoop();
            stopPerformanceMetrics();

            analysisActive = false;

            if (socket === ws) {
                socket = null;
            }

            setConnection("Disconnected", false);
            setButtons();

            if (!opened) {
                reject(
                    new Error(
                        `WebSocket closed before connecting (code ${event.code}).`
                    )
                );
            } else if (!stopInProgress) {
                setText(ui.formStatus, "Connection lost");
                setText(ui.feedback, "The connection to the ML service was lost.");

                if (sessionId) {
                    deleteSession();
                }
            }
        };
    });
}

// ============================================================
// Start analysis
// ============================================================

async function startAnalysis() {
    if (analysisActive || socket) return;

    if (!cameraStream) {
        showError("Start the camera first.");
        return;
    }

    try {
        resetMetrics();

        setText(ui.formStatus, "Creating session...");
        setText(ui.feedback, "Connecting to ML service...");

        await createSession();

        const wsUrl =
            `${CONFIG.wsBase}/api/v1/analyze/` +
            encodeURIComponent(sessionId);

        setText(ui.formStatus, "Connecting...");
        await connectWebSocket(wsUrl);

    } catch (error) {
        analysisActive = false;

        stopFrameLoop();
        stopPerformanceMetrics();

        setConnection("Disconnected", false);

        showError(error.message);

        if (socket) {
            const currentSocket = socket;
            socket = null;

            if (
                currentSocket.readyState === WebSocket.OPEN ||
                currentSocket.readyState === WebSocket.CONNECTING
            ) {
                currentSocket.close();
            }
        }

        if (sessionId) {
            await deleteSession();
        }

        setButtons();
    }
}

// ============================================================
// Frame transmission
// ============================================================

function startFrameLoop() {
    stopFrameLoop();

    frameTimer = setInterval(
        sendFrame,
        1000 / CONFIG.frameRate
    );
}

function stopFrameLoop() {
    if (frameTimer) {
        clearInterval(frameTimer);
        frameTimer = null;
    }
}

function sendFrame() {
    if (!analysisActive) return;

    if (!socket || socket.readyState !== WebSocket.OPEN) {
        return;
    }

    if (!ui.camera.videoWidth || !ui.camera.videoHeight) {
        return;
    }

    // Avoid building up a large outgoing WebSocket queue.
    if (socket.bufferedAmount > CONFIG.maxBufferedBytes) {
        debug("Frame skipped: WebSocket buffer is full");
        return;
    }

    try {
        const originalWidth = ui.camera.videoWidth;
        const originalHeight = ui.camera.videoHeight;

        const scale = Math.min(
            1,
            CONFIG.maxFrameWidth / originalWidth
        );

        const width = Math.round(originalWidth * scale);
        const height = Math.round(originalHeight * scale);

        frameCanvas.width = width;
        frameCanvas.height = height;

        frameContext.drawImage(
            ui.camera,
            0,
            0,
            width,
            height
        );

        const dataUrl = frameCanvas.toDataURL(
            "image/jpeg",
            CONFIG.jpegQuality
        );

        const base64Image = dataUrl.substring(
            dataUrl.indexOf(",") + 1
        );

        const frameId = framesSent + 1;

        socket.send(JSON.stringify({
            type: "frame",
            frame_id: frameId,
            timestamp: performance.now(),
            image: base64Image
        }));

        framesSent = frameId;

        setText(ui.framesSent, framesSent);

    } catch (error) {
        debug("Frame transmission failed", {
            error: error.message
        });
    }
}

// ============================================================
// Incoming WebSocket messages
// ============================================================

function handleServerMessage(rawMessage) {
    let message;

    try {
        message = JSON.parse(rawMessage);
    } catch {
        debug("Invalid JSON from server", rawMessage);
        return;
    }

    switch (message.type) {
        case "result":
            handleResult(message);
            break;

        case "summary":
            handleSummary(message);
            break;

        case "error":
            handleApiError(message);
            break;

        default:
            debug("Unknown message type", message);
    }
}

// ============================================================
// Result
// ============================================================

function handleResult(data) {
    lastResult = data;
    resultsReceived++;

    setText(ui.reps, data.rep_count ?? 0);

    setText(
        ui.score,
        data.score == null ? "—" : `${data.score}/100`
    );

    setText(ui.arm, data.side ?? "—");

    // Protocol v1.0 does not provide pose confidence.
    setText(ui.confidence, "N/A");

    setText(
        ui.formStatus,
        data.status ?? data.phase ?? "—"
    );

    setText(
        ui.feedback,
        data.feedback ?? "No feedback"
    );

    setText(
        ui.elbowAngle,
        data.elbow_angle == null
            ? "—"
            : `${Number(data.elbow_angle).toFixed(1)}°`
    );

    // These values are not included in the documented protocol.
    setText(ui.shoulderAngle, "—");
    setText(ui.torsoAngle, "—");

    setText(
        ui.latency,
        data.latency_ms == null
            ? "—"
            : `${Number(data.latency_ms).toFixed(2)} ms`
    );

    setText(
        ui.errors,
        formatErrors(data.errors)
    );

    if (data.phase === "no_pose" || data.pose_ok === false) {
        setText(ui.formStatus, "No pose detected");
    }

    if (data.rep_event) {
        debug("Repetition completed", data.rep_event);
    }
}

function formatErrors(errors) {
    if (!Array.isArray(errors) || errors.length === 0) {
        return "No form errors";
    }

    return errors.map(error => {
        const confidence =
            error.confidence == null
                ? ""
                : ` (${(error.confidence * 100).toFixed(0)}%)`;

        return `${error.type}${confidence}`;
    }).join("\n");
}

// ============================================================
// Summary
// ============================================================

function handleSummary(summary) {
    debug("Workout summary received", summary);

    setText(ui.formStatus, "Workout completed");

    setText(
        ui.feedback,
        [
            `Total reps: ${summary.total_reps ?? 0}`,
            `Average score: ${summary.average_score ?? "—"}`,
            `Good reps: ${summary.good_reps ?? 0}`,
            `Incorrect reps: ${summary.incorrect_reps ?? 0}`,
            `Most common error: ${summary.most_common_error ?? "None"}`
        ].join("\n")
    );

    if (summaryResolver) {
        summaryResolver();
        summaryResolver = null;
    }
}

// ============================================================
// API errors
// ============================================================

function handleApiError(error) {
    const message =
        `${error.code ?? "unknown"}: ${error.detail ?? "Unknown error"}`;

    setText(ui.formStatus, "API Error");
    setText(ui.feedback, message);

    debug("API error received", error);
}

// ============================================================
// Performance metrics
// ============================================================

function resetMetrics() {
    framesSent = 0;
    resultsReceived = 0;

    lastResultsReceived = 0;

    cameraFps = 0;
    processingFps = 0;

    lastResult = null;

    setText(ui.reps, "0");
    setText(ui.score, "—");
    setText(ui.arm, "—");
    setText(ui.confidence, "—");

    setText(ui.cameraFps, "0");
    setText(ui.processingFps, "0");
    setText(ui.latency, "—");
    setText(ui.framesSent, "0");

    setText(ui.formStatus, "Waiting for analysis");
    setText(ui.errors, "—");

    setText(ui.elbowAngle, "—");
    setText(ui.shoulderAngle, "—");
    setText(ui.torsoAngle, "—");
}

function startPerformanceMetrics() {
    stopPerformanceMetrics();

    lastResultsReceived = resultsReceived;

    metricsTimer = setInterval(() => {
        processingFps =
            resultsReceived - lastResultsReceived;

        lastResultsReceived = resultsReceived;

        setText(
            ui.processingFps,
            processingFps
        );
    }, 1000);
}

function stopPerformanceMetrics() {
    if (metricsTimer) {
        clearInterval(metricsTimer);
        metricsTimer = null;
    }

    processingFps = 0;
}

// ============================================================
// REST: Delete session
// ============================================================

async function deleteSession() {
    if (!sessionId) return;

    const id = sessionId;

    // Clear immediately to prevent duplicate DELETE requests.
    sessionId = null;

    try {
        const response = await fetch(
            `${CONFIG.apiBase}/api/v1/sessions/${encodeURIComponent(id)}`,
            {
                method: "DELETE"
            }
        );

        if (!response.ok) {
            debug("Session deletion failed", {
                status: response.status
            });
        } else {
            debug("Session deleted", {
                sessionId: id
            });
        }

    } catch (error) {
        debug("Session deletion request failed", {
            error: error.message
        });
    }
}

// ============================================================
// Stop analysis
// ============================================================

async function stopAnalysis() {
    if (stopInProgress) return;

    if (!socket && !sessionId) {
        analysisActive = false;
        setButtons();
        return;
    }

    stopInProgress = true;

    stopFrameLoop();
    stopPerformanceMetrics();

    analysisActive = false;

    setText(ui.formStatus, "Ending session...");
    setText(ui.feedback, "Waiting for workout summary...");

    setConnection("Ending...", false);

    const currentSocket = socket;

    try {
        if (
            currentSocket &&
            currentSocket.readyState === WebSocket.OPEN
        ) {
            const summaryReceived = new Promise(resolve => {
                const timeout = setTimeout(() => {
                    summaryResolver = null;
                    resolve();
                }, CONFIG.summaryTimeout);

                summaryResolver = () => {
                    clearTimeout(timeout);
                    resolve();
                };
            });

            currentSocket.send(JSON.stringify({
                type: "end"
            }));

            await summaryReceived;

            if (currentSocket.readyState === WebSocket.OPEN) {
                currentSocket.close();
            }
        } else if (
            currentSocket &&
            currentSocket.readyState === WebSocket.CONNECTING
        ) {
            currentSocket.close();
        }

    } catch (error) {
        debug("Error while stopping analysis", {
            error: error.message
        });

    } finally {
        socket = null;

        if (summaryResolver) {
            summaryResolver = null;
        }

        await deleteSession();

        stopInProgress = false;
        analysisActive = false;

        setConnection("Disconnected", false);
        setButtons();

        debug("Analysis stopped");
    }
}

// ============================================================
// Debug panel
// ============================================================

function initializeDebugPanel() {
    if (!ui.toggleDebug || !ui.debugOutput) {
        debug("Debug panel elements not found. Skipping debug toggle.");
        return;
    }

    ui.toggleDebug.addEventListener("click", () => {
        const isHidden =
            window.getComputedStyle(ui.debugOutput).display === "none";

        ui.debugOutput.style.display =
            isHidden ? "block" : "none";
    });
}

// ============================================================
// Controls
// ============================================================

function initializeControls() {
    if (ui.startCamera) {
        ui.startCamera.addEventListener("click", startCamera);
    }

    if (ui.startAnalysis) {
        ui.startAnalysis.addEventListener("click", startAnalysis);
    }

    if (ui.stopAnalysis) {
        ui.stopAnalysis.addEventListener("click", stopAnalysis);
    }

    if (ui.stopCamera) {
        ui.stopCamera.addEventListener("click", stopCamera);
    }
}

// ============================================================
// Cleanup
// ============================================================

window.addEventListener("beforeunload", () => {
    stopFrameLoop();
    stopPerformanceMetrics();
    stopCameraMetrics();

    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop());
    }

    if (socket) {
        socket.close();
    }
});

// ============================================================
// Initialization
// ============================================================

function initializeApp() {
    try {
        requireElements();

        initializeControls();
        initializeDebugPanel();

        setConnection("Disconnected", false);
        setButtons();

        setText(ui.formStatus, "Ready");
        setText(ui.feedback, "Start the camera to begin.");

        debug("Biceps Curl ML dashboard initialized", {
            api: CONFIG.apiBase,
            websocket: CONFIG.wsBase,
            protocol: CONFIG.protocolVersion,
            frameRate: CONFIG.frameRate
        });

    } catch (error) {
        console.error("Dashboard initialization failed:", error);
        showError(error.message);
    }
}

initializeApp();
