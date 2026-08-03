import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/cameras/presentation/widgets/camera_card.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
    'CameraCard online renders camera name and restricted zone badge',
    (tester) async {
      final camera = Camera(
        cameraId: 'cam_01',
        name: 'Camera phòng ngủ',
        zoneId: 'zone_bedroom',
        zoneName: 'Phòng ngủ',
        isRestrictedZone: true,
        status: CameraStatus.online,
        lastSnapshotAt: DateTime(2026, 8, 2, 14, 29),
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: CameraCard(camera: camera, onTap: () {}),
          ),
        ),
      );

      expect(find.text('Camera phòng ngủ'), findsOneWidget);
      expect(find.text('Khu vực nguy hiểm'), findsOneWidget);
      expect(find.text('Hoạt động'), findsOneWidget);
    },
  );

  testWidgets(
    'CameraCard offline displays Mất kết nối and never green marker',
    (tester) async {
      final camera = Camera(
        cameraId: 'cam_03',
        name: 'Camera cầu thang',
        zoneId: 'zone_stairs',
        zoneName: 'Cầu thang',
        isRestrictedZone: true,
        status: CameraStatus.offline,
        lastSnapshotAt: DateTime(2026, 8, 2, 14, 28),
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: CameraCard(camera: camera, onTap: () {}),
          ),
        ),
      );

      expect(find.text('Camera cầu thang'), findsOneWidget);
      expect(find.text('Mất kết nối'), findsOneWidget);
      expect(find.text('Kiểm tra nguồn điện'), findsOneWidget);
    },
  );
}
