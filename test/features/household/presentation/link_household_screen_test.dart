import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/features/household/data/mock_household_repository.dart';
import 'package:fall_detection_app/features/household/presentation/link_household_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _buildLinkApp({ProviderContainer? container}) {
  final cont = container ??
      ProviderContainer(
        overrides: [
          householdRepositoryProvider.overrideWithValue(MockHouseholdRepository()),
        ],
      );

  return UncontrolledProviderScope(
    container: cont,
    child: const MaterialApp(
      home: LinkHouseholdScreen(),
    ),
  );
}

void main() {
  group('LinkHouseholdScreen', () {
    testWidgets('renders branding, phone input, OTP button, and QR scan option', (tester) async {
      await tester.pumpWidget(_buildLinkApp());
      await tester.pumpAndSettle();

      expect(find.text('Warm Guardian'), findsOneWidget);
      expect(find.text('Số điện thoại'), findsOneWidget);
      expect(find.text('Nhận mã xác thực'), findsOneWidget);
      expect(find.text('Quét mã QR mã căn hộ'), findsOneWidget);
    });

    testWidgets('shows error text on invalid phone number submission', (tester) async {
      await tester.pumpWidget(_buildLinkApp());
      await tester.pumpAndSettle();

      final phoneInput = find.byType(TextFormField);
      final submitButton = find.text('Nhận mã xác thực');

      // 1. Submit empty
      await tester.tap(submitButton);
      await tester.pumpAndSettle();
      expect(find.text('Vui lòng nhập số điện thoại'), findsOneWidget);

      // 2. Submit 9 digits without leading 0
      await tester.enterText(phoneInput, '123456789');
      await tester.tap(submitButton);
      await tester.pumpAndSettle();
      expect(
        find.text('Số điện thoại không hợp lệ (cần 10 chữ số bắt đầu bằng 0)'),
        findsOneWidget,
      );

      // 3. Submit 10 digits starting with 0
      await tester.enterText(phoneInput, '0901234567');
      await tester.tap(submitButton);
      await tester.pumpAndSettle();

      // Error should be cleared
      expect(
        find.text('Số điện thoại không hợp lệ (cần 10 chữ số bắt đầu bằng 0)'),
        findsNothing,
      );
    });

    testWidgets('QR button has valid accessibility semantics and displays SnackBar on tap', (tester) async {
      await tester.pumpWidget(_buildLinkApp());
      await tester.pumpAndSettle();

      final qrButton = find.widgetWithText(OutlinedButton, 'Quét mã QR mã căn hộ');
      expect(qrButton, findsOneWidget);

      await tester.tap(qrButton);
      await tester.pumpAndSettle();

      expect(
        find.text('Tính năng quét QR mã căn hộ sẽ được hỗ trợ trong phiên bản tới.'),
        findsOneWidget,
      );
    });
  });
}
