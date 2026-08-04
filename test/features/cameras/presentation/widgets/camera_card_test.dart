import 'package:fall_detection_app/core/theme/app_colors.dart';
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
    'CameraCard offline displays Mất kết nối, zone name note, and never green status marker',
    (tester) async {
      final camera = Camera(
        cameraId: 'cam_04',
        name: 'Camera phòng khách',
        zoneId: 'zone_living',
        zoneName: 'Phòng khách',
        isRestrictedZone: false,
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

      expect(find.text('Camera phòng khách'), findsOneWidget);
      expect(find.text('Mất kết nối'), findsOneWidget);
      expect(find.text('Kiểm tra nguồn điện'), findsOneWidget);

      // Verify status dot is grayAccent, never greenAccent
      final dot = tester.widget<Container>(
        find.descendant(
          of: find.byType(CameraCard),
          matching: find.byWidgetPredicate(
            (widget) =>
                widget is Container &&
                widget.decoration is BoxDecoration &&
                (widget.decoration as BoxDecoration).shape == BoxShape.circle,
          ),
        ),
      );
      final dotDecoration = dot.decoration as BoxDecoration;
      expect(dotDecoration.color, AppColors.grayAccent);
      expect(dotDecoration.color, isNot(AppColors.greenAccent));
    },
  );

  testWidgets(
    'CameraCard high-risk offline camera displays both Mất kết nối and Khu vực nguy hiểm semantics',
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

      // Verify restricted zone badge & semantics
      expect(find.text('Khu vực nguy hiểm'), findsOneWidget);
      expect(
        find.byWidgetPredicate(
          (widget) =>
              widget is Semantics &&
              widget.properties.label == 'Khu vực nguy hiểm',
        ),
        findsOneWidget,
      );

      // Verify no green status marker is used for offline state
      final dot = tester.widget<Container>(
        find.descendant(
          of: find.byType(CameraCard),
          matching: find.byWidgetPredicate(
            (widget) =>
                widget is Container &&
                widget.decoration is BoxDecoration &&
                (widget.decoration as BoxDecoration).shape == BoxShape.circle,
          ),
        ),
      );
      final dotDecoration = dot.decoration as BoxDecoration;
      expect(dotDecoration.color, isNot(AppColors.greenAccent));
    },
  );
}
