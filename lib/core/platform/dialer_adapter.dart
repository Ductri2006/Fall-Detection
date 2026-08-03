import 'package:flutter/foundation.dart';
import 'package:url_launcher/url_launcher.dart';

abstract class DialerAdapter {
  Future<bool> openDialer(String phoneNumber);
}

class UrlLauncherDialerAdapter implements DialerAdapter {
  const UrlLauncherDialerAdapter({
    this.launchUrlFn,
  });

  final Future<bool> Function(Uri uri)? launchUrlFn;

  @override
  Future<bool> openDialer(String phoneNumber) async {
    final sanitizedNumber = phoneNumber.trim().replaceAll(RegExp(r'\s+'), '');
    final uri = Uri(scheme: 'tel', path: sanitizedNumber);

    if (launchUrlFn != null) {
      return launchUrlFn!(uri);
    }

    try {
      if (await canLaunchUrl(uri)) {
        return await launchUrl(uri);
      }
    } catch (e) {
      debugPrint('Error launching dialer URI: $e');
    }
    return false;
  }
}

class FakeDialerAdapter implements DialerAdapter {
  String? lastOpenedPhoneNumber;
  Uri? lastOpenedUri;
  bool shouldSucceed = true;

  @override
  Future<bool> openDialer(String phoneNumber) async {
    final sanitizedNumber = phoneNumber.trim().replaceAll(RegExp(r'\s+'), '');
    lastOpenedPhoneNumber = sanitizedNumber;
    lastOpenedUri = Uri(scheme: 'tel', path: sanitizedNumber);
    return shouldSucceed;
  }
}
