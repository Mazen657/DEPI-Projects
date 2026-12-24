# Flutter integration (Phase 10 reference)

The Flutter app only captures frames and renders results; nothing ML-specific lives in the app.
Add `web_socket_channel` and `camera`.

```dart
final ch = WebSocketChannel.connect(Uri.parse('ws://HOST:8000/api/v1/analyze/$sessionId'));
ch.sink.add(jsonEncode({'type': 'start', 'protocol_version': '1.0', 'exercise': 'biceps_curl'}));

// ~10-15 fps: send a downscaled (e.g. 480 px wide) JPEG
Future<void> sendFrame(int id, Uint8List jpeg) async => ch.sink.add(jsonEncode({
  'type': 'frame', 'frame_id': id,
  'timestamp': DateTime.now().millisecondsSinceEpoch, 'image': base64Encode(jpeg)}));

ch.stream.listen((raw) {
  final m = jsonDecode(raw as String);
  switch (m['type']) {
    case 'result':  // m['rep_count'], m['score'], m['feedback'], m['errors'], m['status'], m['phase']
      break;
    case 'summary': // show the workout summary screen
      break;
    case 'error':   break;
  }
});
// when finished: ch.sink.add(jsonEncode({'type': 'end'}));
```
Tips: send the next frame only after the previous result arrives (or cap at ~12 fps); keep the phone in
portrait/landscape consistently (the server reads the aspect ratio from each image); show `feedback` as-is, it is already rate limited.
