import 'package:fall_detection_app/features/cameras/domain/camera.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/domain/fall_event_action.dart';
import 'package:fall_detection_app/features/household/domain/household_member.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final event = FallEvent(
    eventId: 'evt_001',
    cameraId: 'cam_02',
    zoneName: 'Phòng tắm',
    timestamp: DateTime(2026, 8, 2, 14, 30),
    confidence: 0.92,
    verified: true,
    snapshotAssetPath: 'assets/mock/bathroom.png',
    status: FallEventStatus.pending,
  );

  test('copyWith changes only the event status', () {
    final updated = event.copyWith(status: FallEventStatus.needsHelp);

    expect(updated.status, FallEventStatus.needsHelp);
    expect(updated.eventId, event.eventId);
    expect(updated.cameraId, event.cameraId);
    expect(updated.zoneName, event.zoneName);
    expect(updated.timestamp, event.timestamp);
    expect(updated.confidence, event.confidence);
    expect(updated.verified, event.verified);
    expect(updated.snapshotAssetPath, event.snapshotAssetPath);
  });

  test('event statuses expose exact Vietnamese labels', () {
    expect(FallEventStatus.pending.label, 'Đang chờ kiểm tra');
    expect(FallEventStatus.needsHelp.label, 'Cần trợ giúp');
    expect(FallEventStatus.confirmedSafe.label, 'Đã xác nhận an toàn');
    expect(FallEventStatus.falseAlarm.label, 'Báo giả');
  });

  test('household notification preferences are defensively immutable', () {
    final sourcePreferences = <String, bool>{'bathroom': true};
    final member = HouseholdMember(
      userId: 'usr_001',
      name: 'Minh',
      role: HouseholdRole.owner,
      phoneNumber: '0901234567',
      canReceiveEmergencyCalls: true,
      zoneNotificationPrefs: sourcePreferences,
    );

    sourcePreferences['bathroom'] = false;

    expect(member.zoneNotificationPrefs, {'bathroom': true});
    expect(
      () => member.zoneNotificationPrefs['staircase'] = true,
      throwsUnsupportedError,
    );
  });

  test('valid contact audit actions retain their contact data', () {
    final timestamp = DateTime(2026, 8, 2, 14, 31);
    final selected = FallEventAction(
      actionId: 'act_001',
      eventId: 'evt_001',
      type: FallEventActionType.contactSelected,
      actorId: 'usr_001',
      timestamp: timestamp,
      contactTarget: '115',
    );
    final dialerOpened = FallEventAction(
      actionId: 'act_002',
      eventId: 'evt_001',
      type: FallEventActionType.dialerOpened,
      actorId: 'usr_001',
      timestamp: timestamp,
      contactTarget: '0901234567',
    );
    final outcomeRecorded = FallEventAction(
      actionId: 'act_003',
      eventId: 'evt_001',
      type: FallEventActionType.contactOutcomeRecorded,
      actorId: 'usr_001',
      timestamp: timestamp,
      contactTarget: '0901234567',
      contactOutcome: ContactOutcome.reached,
    );

    expect(selected.contactTarget, '115');
    expect(selected.contactOutcome, isNull);
    expect(dialerOpened.contactTarget, '0901234567');
    expect(dialerOpened.contactOutcome, isNull);
    expect(outcomeRecorded.contactTarget, '0901234567');
    expect(outcomeRecorded.contactOutcome, ContactOutcome.reached);
  });

  test('contact selection and dialer actions reject invalid contact data', () {
    for (final type in [
      FallEventActionType.contactSelected,
      FallEventActionType.dialerOpened,
    ]) {
      expect(
        () => FallEventAction(
          actionId: 'act_invalid',
          eventId: 'evt_001',
          type: type,
          actorId: 'usr_001',
          timestamp: DateTime(2026, 8, 2),
        ),
        throwsArgumentError,
      );
      expect(
        () => FallEventAction(
          actionId: 'act_invalid',
          eventId: 'evt_001',
          type: type,
          actorId: 'usr_001',
          timestamp: DateTime(2026, 8, 2),
          contactTarget: '   ',
        ),
        throwsArgumentError,
      );
      expect(
        () => FallEventAction(
          actionId: 'act_invalid',
          eventId: 'evt_001',
          type: type,
          actorId: 'usr_001',
          timestamp: DateTime(2026, 8, 2),
          contactTarget: '115',
          contactOutcome: ContactOutcome.reached,
        ),
        throwsArgumentError,
      );
    }
  });

  test('contact outcome actions require both target and outcome', () {
    expect(
      () => FallEventAction(
        actionId: 'act_invalid',
        eventId: 'evt_001',
        type: FallEventActionType.contactOutcomeRecorded,
        actorId: 'usr_001',
        timestamp: DateTime(2026, 8, 2),
        contactOutcome: ContactOutcome.notReached,
      ),
      throwsArgumentError,
    );
    expect(
      () => FallEventAction(
        actionId: 'act_invalid',
        eventId: 'evt_001',
        type: FallEventActionType.contactOutcomeRecorded,
        actorId: 'usr_001',
        timestamp: DateTime(2026, 8, 2),
        contactTarget: '115',
      ),
      throwsArgumentError,
    );
  });

  test('non-contact actions reject all contact fields', () {
    for (final type in [
      FallEventActionType.markedNeedsHelp,
      FallEventActionType.confirmedSafe,
      FallEventActionType.falseAlarm,
      FallEventActionType.undidDirectConfirmedSafe,
    ]) {
      expect(
        () => FallEventAction(
          actionId: 'act_invalid',
          eventId: 'evt_001',
          type: type,
          actorId: 'usr_001',
          timestamp: DateTime(2026, 8, 2),
          contactTarget: '115',
        ),
        throwsArgumentError,
      );
      expect(
        () => FallEventAction(
          actionId: 'act_invalid',
          eventId: 'evt_001',
          type: type,
          actorId: 'usr_001',
          timestamp: DateTime(2026, 8, 2),
          contactOutcome: ContactOutcome.reached,
        ),
        throwsArgumentError,
      );
    }
  });

  test('domain models normalize date inputs to UTC', () {
    final localTimestamp = DateTime(2026, 8, 2, 14, 30);
    final camera = Camera(
      cameraId: 'cam_02',
      name: 'Camera phòng tắm',
      zoneId: 'zone_02',
      zoneName: 'Phòng tắm',
      isRestrictedZone: true,
      status: CameraStatus.online,
      lastSnapshotAt: localTimestamp,
    );
    final timestampedEvent = FallEvent(
      eventId: 'evt_utc',
      cameraId: 'cam_02',
      zoneName: 'Phòng tắm',
      timestamp: localTimestamp,
      confidence: 0.92,
      verified: true,
      snapshotAssetPath: 'assets/mock/bathroom.png',
      status: FallEventStatus.pending,
    );
    final action = FallEventAction(
      actionId: 'act_utc',
      eventId: 'evt_utc',
      type: FallEventActionType.markedNeedsHelp,
      actorId: 'usr_001',
      timestamp: localTimestamp,
    );

    expect(localTimestamp.isUtc, isFalse);
    expect(camera.lastSnapshotAt, localTimestamp.toUtc());
    expect(camera.lastSnapshotAt!.isUtc, isTrue);
    expect(timestampedEvent.timestamp, localTimestamp.toUtc());
    expect(timestampedEvent.timestamp.isUtc, isTrue);
    expect(action.timestamp, localTimestamp.toUtc());
    expect(action.timestamp.isUtc, isTrue);
  });
}
