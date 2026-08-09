import 'package:fall_detection_app/features/cameras/data/mock_camera_repository.dart';
import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('MockCameraRepository', () {
    test('streams five immutable cameras after the initial delay', () async {
      final repository = MockCameraRepository();
      final stopwatch = Stopwatch()..start();

      final cameras = await repository.watchCameras().first;

      stopwatch.stop();
      expect(
        stopwatch.elapsed,
        greaterThanOrEqualTo(const Duration(milliseconds: 200)),
      );
      expect(cameras, hasLength(5));
      expect(
        () => cameras.add(
          Camera(
            cameraId: 'extra',
            name: 'Extra',
            zoneId: 'zone_extra',
            zoneName: 'Extra',
            isRestrictedZone: false,
            status: CameraStatus.online,
          ),
        ),
        throwsUnsupportedError,
      );
    });

    test('marks the stairs camera offline and restricted', () async {
      final repository = MockCameraRepository();

      final cameras = await repository.watchCameras().first;
      final stairs = cameras.singleWhere(
        (camera) => camera.zoneName == 'Cầu thang',
      );

      expect(stairs.cameraId, 'cam_03');
      expect(stairs.status, CameraStatus.offline);
      expect(stairs.isRestrictedZone, isTrue);
      expect(stairs.lastSnapshotAt, DateTime.utc(2026, 8, 2, 14, 28));
    });

    test('looks up cameras by id and returns null for a missing id', () async {
      final repository = MockCameraRepository();

      final camera = await repository.getCameraById('cam_02');
      final missing = await repository.getCameraById('missing');

      expect(camera?.name, 'Camera phòng tắm');
      expect(camera?.lastSnapshotAt, DateTime.utc(2026, 8, 2, 14, 30));
      expect(missing, isNull);
    });
  });
}
