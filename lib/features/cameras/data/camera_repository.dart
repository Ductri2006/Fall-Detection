import 'package:fall_detection_app/features/cameras/domain/camera.dart';

abstract interface class CameraRepository {
  Stream<List<Camera>> watchCameras();

  Future<Camera?> getCameraById(String cameraId);
}
