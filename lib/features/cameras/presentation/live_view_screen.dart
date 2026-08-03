import 'package:flutter/material.dart';

class LiveViewScreen extends StatelessWidget {
  const LiveViewScreen({required this.cameraId, this.eventId, super.key});

  final String cameraId;
  final String? eventId;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('Live View $cameraId')),
      body: Center(
        child: Text('Live View Stub for Camera: $cameraId, Event: $eventId'),
      ),
    );
  }
}
