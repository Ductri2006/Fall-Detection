import 'package:fall_detection_app/core/platform/dialer_adapter.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('DialerAdapter', () {
    test('UrlLauncherDialerAdapter constructs tel: URI properly', () async {
      Uri? capturedUri;
      final adapter = UrlLauncherDialerAdapter(
        launchUrlFn: (uri) async {
          capturedUri = uri;
          return true;
        },
      );

      final success = await adapter.openDialer('+84 912 345 678');
      expect(success, isTrue);
      expect(capturedUri, Uri(scheme: 'tel', path: '+84912345678'));
    });

    test(
      'FakeDialerAdapter captures phone number without invoking url_launcher',
      () async {
        final fakeAdapter = FakeDialerAdapter();
        final success = await fakeAdapter.openDialer('115');

        expect(success, isTrue);
        expect(fakeAdapter.lastOpenedPhoneNumber, '115');
        expect(fakeAdapter.lastOpenedUri, Uri(scheme: 'tel', path: '115'));
      },
    );
  });
}
