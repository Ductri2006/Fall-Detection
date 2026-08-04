import 'package:fall_detection_app/app/bootstrap/app_providers.dart';
import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class LinkHouseholdScreen extends ConsumerStatefulWidget {
  const LinkHouseholdScreen({super.key});

  @override
  ConsumerState<LinkHouseholdScreen> createState() =>
      _LinkHouseholdScreenState();
}

class _LinkHouseholdScreenState extends ConsumerState<LinkHouseholdScreen> {
  final _formKey = GlobalKey<FormState>();
  final _phoneController = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _phoneController.dispose();
    super.dispose();
  }

  String? _validatePhone(String? value) {
    if (value == null || value.trim().isEmpty) {
      return 'Vui lòng nhập số điện thoại';
    }
    final cleaned = value.replaceAll(RegExp(r'[\s-]'), '');
    if (!RegExp(r'^0\d{9}$').hasMatch(cleaned)) {
      return 'Số điện thoại không hợp lệ (cần 10 chữ số bắt đầu bằng 0)';
    }
    return null;
  }

  Future<void> _handleLinkPhone() async {
    if (!(_formKey.currentState?.validate() ?? false)) {
      return;
    }

    setState(() => _isLoading = true);

    try {
      final cleaned = _phoneController.text.replaceAll(RegExp(r'[\s-]'), '');
      await ref.read(householdRepositoryProvider).linkWithPhone(cleaned);
      if (mounted) {
        final router = GoRouter.maybeOf(context);
        if (router != null) {
          router.go('/home');
        }
      }
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  void _handleQrScan() {
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text(
          'Tính năng quét QR mã căn hộ sẽ được hỗ trợ trong phiên bản tới.',
        ),
        duration: Duration(seconds: 3),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(AppSpacing.x3),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // 1. App Logo / Branding
                Icon(
                  Icons.shield_outlined,
                  size: 64,
                  color: AppColors.primaryAction,
                ),
                const SizedBox(height: AppSpacing.x2),
                const Text(
                  'Warm Guardian',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 24,
                    fontWeight: FontWeight.w700,
                    color: AppColors.textPrimary,
                  ),
                ),
                const SizedBox(height: 6),
                const Text(
                  'Hệ thống giám sát té ngã & bảo vệ người thân',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 14,
                    color: AppColors.textSecondary,
                  ),
                ),

                const SizedBox(height: AppSpacing.x4),

                // 2. Card Form Container
                Card(
                  elevation: 0,
                  color: AppColors.surface,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
                    side: const BorderSide(color: AppColors.graySurface),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(AppSpacing.x3),
                    child: Form(
                      key: _formKey,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          const Text(
                            'Liên kết hộ gia đình',
                            style: TextStyle(
                              fontSize: 18,
                              fontWeight: FontWeight.w700,
                              color: AppColors.textPrimary,
                            ),
                          ),
                          const SizedBox(height: 6),
                          const Text(
                            'Nhập số điện thoại đã đăng ký dịch vụ để kết nối với thiết bị tại nhà.',
                            style: TextStyle(
                              fontSize: 14,
                              color: AppColors.textSecondary,
                            ),
                          ),
                          const SizedBox(height: AppSpacing.x3),

                          // Phone Number Input
                          TextFormField(
                            controller: _phoneController,
                            keyboardType: TextInputType.phone,
                            decoration: InputDecoration(
                              labelText: 'Số điện thoại',
                              hintText: '0901234567',
                              prefixIcon: const Icon(Icons.phone_outlined),
                              border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(
                                  AppSpacing.controlRadius,
                                ),
                              ),
                            ),
                            validator: _validatePhone,
                            enabled: !_isLoading,
                          ),

                          const SizedBox(height: AppSpacing.x3),

                          // Submit Action Button
                          SizedBox(
                            height: 48,
                            child: FilledButton(
                              onPressed: _isLoading ? null : _handleLinkPhone,
                              style: FilledButton.styleFrom(
                                backgroundColor: AppColors.primaryAction,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(
                                    AppSpacing.controlRadius,
                                  ),
                                ),
                              ),
                              child: _isLoading
                                  ? const SizedBox(
                                      width: 24,
                                      height: 24,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2.5,
                                        valueColor:
                                            AlwaysStoppedAnimation<Color>(
                                              Colors.white,
                                            ),
                                      ),
                                    )
                                  : const Text(
                                      'Nhận mã xác thực',
                                      style: TextStyle(
                                        fontSize: 16,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                            ),
                          ),

                          const SizedBox(height: AppSpacing.x2),

                          // QR Alternative Button
                          Semantics(
                            label: 'Quét mã QR thay thế',
                            button: true,
                            child: SizedBox(
                              height: 48,
                              child: OutlinedButton.icon(
                                onPressed: _isLoading ? null : _handleQrScan,
                                icon: const Icon(Icons.qr_code_scanner_rounded),
                                label: const Text(
                                  'Quét mã QR mã căn hộ',
                                  style: TextStyle(fontSize: 15),
                                ),
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: AppColors.primaryAction,
                                  side: const BorderSide(
                                    color: AppColors.primaryAction,
                                  ),
                                  shape: RoundedRectangleBorder(
                                    borderRadius: BorderRadius.circular(
                                      AppSpacing.controlRadius,
                                    ),
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
