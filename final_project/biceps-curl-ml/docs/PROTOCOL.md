# Real-time protocol v1.0

Timestamps are client **milliseconds** (monotonic clock). Pose estimation always runs on the server.

## REST
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness, model version |
| GET | `/api/v1/model` | model info + training metadata |
| POST | `/api/v1/sessions` | create session `{exercise, camera}` |
| GET | `/api/v1/sessions/{id}` | session info + latency stats |
| GET | `/api/v1/sessions/{id}/summary` | workout summary |
| DELETE | `/api/v1/sessions/{id}` | end + free session |

## WebSocket `WS /api/v1/analyze/{session_id}`
Client -> server
```json
{"type":"start","protocol_version":"1.0","exercise":"biceps_curl","camera":{"source":"phone","view":"side"}}
{"type":"frame","frame_id":120,"timestamp":1712345678123,"image":"<base64 JPEG>"}
{"type":"ping"}
{"type":"end"}
```
Server -> client
```json
{"type":"result","protocol_version":"1.0","session_id":"abc123","frame_id":120,"timestamp":1712345678123,
 "rep_count":8,"phase":"curling","status":"Good","score":87,"avg_score":85,
 "errors":[{"type":"elbow_drift","confidence":0.91}],"feedback":"Keep your elbows closer to your body.",
 "pose_ok":true,"elbow_angle":92.4,"side":"left","rep_event":null,"dropped_frames":0,"latency_ms":0.4}
```
* `phase`: `calibrating | ready | curling | peak_contraction | returning | no_pose`
* `score`/`errors` refer to the **last completed rep** (null/empty before the first rep). `rep_event` is set on the frame that completes a rep.
* Low confidence pose: `pose_ok:false`, `phase:"no_pose"`, and after 3 bad frames `feedback:"Pose not detected clearly. Please move into the camera frame."`. No evaluation is produced from those frames.
* `end` -> `{"type":"summary","total_reps":12,"average_score":89,"good_reps":9,"incorrect_reps":3,"most_common_error":"elbow_drift",...}`
* Errors: `{"type":"error","code":"bad_message|bad_image|bad_frame|unsupported_protocol|landmarks_disabled|processing_error","detail":"..."}`; the session stays open.
* Backpressure: the server queues max 2 frames and drops the oldest when behind (`dropped_frames` reports it).
* Major protocol version must match (`1.x`).
* Debug/on-device-pose option: `{"landmarks":[[x,y,vis]*33],"aspect":1.78}` instead of `image`, accepted only when `api.allow_client_landmarks: true`. Model results from the client are never accepted.
