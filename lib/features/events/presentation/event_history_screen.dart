import 'package:fall_detection_app/core/theme/app_colors.dart';
import 'package:fall_detection_app/core/theme/app_spacing.dart';
import 'package:fall_detection_app/core/widgets/app_async_view.dart';
import 'package:fall_detection_app/core/widgets/empty_state.dart';
import 'package:fall_detection_app/features/events/application/event_providers.dart';
import 'package:fall_detection_app/features/events/domain/fall_event.dart';
import 'package:fall_detection_app/features/events/presentation/widgets/status_badge.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

enum EventHistoryStatusFilter {
  all('Tất cả'),
  needsHelp('Cần hỗ trợ'),
  safe('An toàn'),
  falseAlarm('Báo giả');

  const EventHistoryStatusFilter(this.label);
  final String label;
}

class EventHistoryScreen extends ConsumerStatefulWidget {
  const EventHistoryScreen({super.key});

  @override
  ConsumerState<EventHistoryScreen> createState() => _EventHistoryScreenState();
}

class _EventHistoryScreenState extends ConsumerState<EventHistoryScreen> {
  EventHistoryStatusFilter _selectedFilter = EventHistoryStatusFilter.all;
  String _searchQuery = '';
  final _searchController = TextEditingController();

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  List<FallEvent> _filterEvents(List<FallEvent> events) {
    return events.where((event) {
      // 1. Status Filter
      if (_selectedFilter == EventHistoryStatusFilter.needsHelp) {
        if (event.status != FallEventStatus.needsHelp) return false;
      } else if (_selectedFilter == EventHistoryStatusFilter.safe) {
        if (event.status != FallEventStatus.confirmedSafe) return false;
      } else if (_selectedFilter == EventHistoryStatusFilter.falseAlarm) {
        if (event.status != FallEventStatus.falseAlarm) return false;
      }

      // 2. Search Filter
      if (_searchQuery.trim().isNotEmpty) {
        final query = _searchQuery.trim().toLowerCase();
        final matchesZone = event.zoneName.toLowerCase().contains(query);
        final matchesId = event.eventId.toLowerCase().contains(query);
        return matchesZone || matchesId;
      }

      return true;
    }).toList();
  }

  @override
  Widget build(BuildContext context) {
    final eventsAsync = ref.watch(eventsProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Lịch sử sự kiện')),
      body: Column(
        children: [
          // 1. Search Bar
          Padding(
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.x2,
              AppSpacing.x1,
              AppSpacing.x2,
              AppSpacing.x1,
            ),
            child: TextField(
              controller: _searchController,
              decoration: InputDecoration(
                hintText: 'Tìm kiếm theo khu vực...',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: _searchQuery.isNotEmpty
                    ? IconButton(
                        icon: const Icon(Icons.clear),
                        tooltip: 'Xóa tìm kiếm',
                        onPressed: () {
                          setState(() {
                            _searchController.clear();
                            _searchQuery = '';
                          });
                        },
                      )
                    : null,
                contentPadding: const EdgeInsets.symmetric(horizontal: 16),
                filled: true,
                fillColor: AppColors.surface,
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(AppSpacing.controlRadius),
                  borderSide: const BorderSide(color: AppColors.graySurface),
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(AppSpacing.controlRadius),
                  borderSide: const BorderSide(color: AppColors.graySurface),
                ),
              ),
              onChanged: (value) {
                setState(() => _searchQuery = value);
              },
            ),
          ),

          // 2. Filter Segmented Bar
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.x2),
            child: Row(
              children: EventHistoryStatusFilter.values.map((filter) {
                final isSelected = filter == _selectedFilter;
                return Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: ChoiceChip(
                    label: Text(filter.label),
                    selected: isSelected,
                    onSelected: (selected) {
                      if (selected) {
                        setState(() => _selectedFilter = filter);
                      }
                    },
                    selectedColor: AppColors.primaryTeal.withValues(
                      alpha: 0.15,
                    ),
                    labelStyle: TextStyle(
                      color: isSelected
                          ? AppColors.primaryTeal
                          : AppColors.textSecondary,
                      fontWeight: isSelected
                          ? FontWeight.w700
                          : FontWeight.w500,
                    ),
                  ),
                );
              }).toList(),
            ),
          ),

          const SizedBox(height: AppSpacing.x1),

          // 3. False Alarm Rate Summary Metric
          eventsAsync.when(
            data: (allEvents) {
              final falseAlarmCount = allEvents
                  .where((e) => e.status == FallEventStatus.falseAlarm)
                  .length;
              final safeCount = allEvents
                  .where((e) => e.status == FallEventStatus.confirmedSafe)
                  .length;
              final resolvedCount = falseAlarmCount + safeCount;

              final rateText = resolvedCount == 0
                  ? 'Chưa đủ dữ liệu'
                  : '${((falseAlarmCount / resolvedCount) * 100).toStringAsFixed(1)}%';

              return Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.x2,
                  vertical: 4,
                ),
                child: Row(
                  children: [
                    const Icon(
                      Icons.analytics_outlined,
                      size: 16,
                      color: AppColors.grayInk,
                    ),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        'Tỷ lệ báo giả: $rateText',
                        style: const TextStyle(
                          fontSize: 13,
                          fontWeight: FontWeight.w600,
                          color: AppColors.grayInk,
                        ),
                      ),
                    ),
                  ],
                ),
              );
            },
            loading: () => const SizedBox.shrink(),
            error: (_, _) => const SizedBox.shrink(),
          ),

          const SizedBox(height: AppSpacing.x1),
          Expanded(
            child: AppAsyncView<List<FallEvent>>(
              value: eventsAsync,
              onRetry: () => ref.invalidate(eventsProvider),
              builder: (allEvents) {
                final filtered = _filterEvents(allEvents);

                if (filtered.isEmpty) {
                  return const EmptyState(
                    title: 'Không tìm thấy sự kiện',
                    message:
                        'Không có sự kiện té ngã nào khớp với bộ lọc hiện tại.',
                    icon: Icons.history_outlined,
                  );
                }

                return ListView.separated(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.x2,
                    vertical: AppSpacing.x1,
                  ),
                  itemCount: filtered.length,
                  separatorBuilder: (_, _) =>
                      const SizedBox(height: AppSpacing.x1),
                  itemBuilder: (context, index) {
                    final event = filtered[index];
                    return _EventHistoryCard(event: event);
                  },
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

class _EventHistoryCard extends StatelessWidget {
  const _EventHistoryCard({required this.event});

  final FallEvent event;

  @override
  Widget build(BuildContext context) {
    final dateFormat = DateFormat('HH:mm - dd/MM/yyyy');
    final confidencePct = (event.confidence * 100).toInt();

    return Card(
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
        side: const BorderSide(color: AppColors.graySurface),
      ),
      child: InkWell(
        onTap: () => context.push('/events/${event.eventId}'),
        borderRadius: BorderRadius.circular(AppSpacing.cardRadius),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.x2),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _ResponsiveEventHeader(event: event),
              const SizedBox(height: 8),
              _ResponsiveEventMetadata(
                timestamp: dateFormat.format(event.timestamp.toLocal()),
                confidencePct: confidencePct,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ResponsiveEventHeader extends StatelessWidget {
  const _ResponsiveEventHeader({required this.event});

  final FallEvent event;

  @override
  Widget build(BuildContext context) {
    final zoneName = Text(
      event.zoneName,
      style: const TextStyle(
        fontSize: 16,
        fontWeight: FontWeight.w700,
        color: AppColors.textPrimary,
      ),
    );
    final badge = StatusBadge(
      status: event.status,
      reviewContext: event.status == FallEventStatus.pending,
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        final compact =
            constraints.maxWidth < 360 ||
            MediaQuery.textScalerOf(context).scale(16) >= 24;
        if (compact) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [zoneName, const SizedBox(height: 8), badge],
          );
        }
        return Row(
          children: [
            Expanded(child: zoneName),
            const SizedBox(width: 8),
            badge,
          ],
        );
      },
    );
  }
}

class _ResponsiveEventMetadata extends StatelessWidget {
  const _ResponsiveEventMetadata({
    required this.timestamp,
    required this.confidencePct,
  });

  final String timestamp;
  final int confidencePct;

  @override
  Widget build(BuildContext context) {
    final time = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(
          Icons.access_time_rounded,
          size: 14,
          color: AppColors.grayAccent,
        ),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            timestamp,
            style: const TextStyle(
              fontSize: 12,
              color: AppColors.textSecondary,
            ),
          ),
        ),
      ],
    );
    final confidence = Text(
      'Độ tin cậy: $confidencePct%',
      style: const TextStyle(
        fontSize: 12,
        fontWeight: FontWeight.w500,
        color: AppColors.textSecondary,
      ),
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        final compact =
            constraints.maxWidth < 360 ||
            MediaQuery.textScalerOf(context).scale(12) >= 18;
        if (compact) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [time, const SizedBox(height: 4), confidence],
          );
        }
        return Row(
          children: [
            Expanded(child: time),
            const SizedBox(width: 8),
            confidence,
          ],
        );
      },
    );
  }
}
