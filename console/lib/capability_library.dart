import 'package:flutter/material.dart';

/// Parent-facing selection catalog, not an inventory of implementation tools.
class CapabilityLibrary extends StatelessWidget {
  const CapabilityLibrary({
    super.key,
    required this.rows,
    required this.selectedId,
    required this.onSelect,
    required this.query,
    required this.onQuery,
    required this.kind,
    required this.onKind,
    this.available = true,
  });

  final List<Map<String, dynamic>> rows;
  final String? selectedId;
  final ValueChanged<Map<String, dynamic>> onSelect;
  final String query;
  final ValueChanged<String> onQuery;
  final String? kind;
  final ValueChanged<String?> onKind;
  final bool available;

  static void validateInventory(Map<String, dynamic> inventory) {
    final rows = inventory['capabilities'];
    if (rows == null) {
      return; // Older publications show an explicit unavailable state.
    }
    if (rows is! List || (inventory['capabilitySchemaVersion'] ?? 1) != 1) {
      throw const FormatException('Unsupported capability inventory');
    }
    final ids = <String>{};
    for (final row in rows) {
      if (row is! Map<String, dynamic> ||
          row['name'] is! String ||
          row['owner'] is! String ||
          !{
            'skill',
            'workflow',
            'tool',
            'agent',
            'background',
          }.contains(row['kind']) ||
          (row['runtimeKind'] != null &&
              !{
                'skill',
                'workflow',
                'tool',
                'agent',
              }.contains(row['runtimeKind'])) ||
          !ids.add(identity(row))) {
        throw const FormatException('Invalid capability declaration');
      }
    }
  }

  static String identity(Map<String, dynamic> row) =>
      row['id']?.toString() ??
      '${row['owner']}:${row['kind']}:${row['name']}:${row['variant'] ?? ''}';

  static String label(String kind) => switch (kind) {
    'skill' => 'Skill',
    'workflow' => 'Workflow',
    'background' || 'background_task' => 'Long-running task',
    'tool' || 'direct_tool' => 'Direct tool',
    'specialist' || 'agent' => 'Specialist',
    _ => 'Unknown kind',
  };

  static IconData icon(String kind) => switch (kind) {
    'skill' => Icons.description_outlined,
    'workflow' => Icons.account_tree_outlined,
    'background' || 'background_task' => Icons.pending_actions_outlined,
    'tool' || 'direct_tool' => Icons.build_outlined,
    'specialist' || 'agent' => Icons.support_agent,
    _ => Icons.help_outline,
  };

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    final q = query.trim().toLowerCase();
    final visible = rows.where((row) {
      return (kind == null || row['kind'] == kind) &&
          [
            row['name'],
            row['description'],
            row['owner'],
            row['variant'],
            label('${row['kind']}'),
          ].join(' ').toLowerCase().contains(q);
    }).toList();
    final kinds = rows.map((row) => '${row['kind']}').toSet().toList()..sort();
    return Material(
      color: cs.surfaceContainerLow,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.all(16),
            child: Text(
              'Capabilities ${rows.length}',
              style: Theme.of(context).textTheme.titleMedium,
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: TextFormField(
              initialValue: query,
              onChanged: onQuery,
              decoration: const InputDecoration(
                labelText: 'Search capabilities',
                prefixIcon: Icon(Icons.search),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(12),
            child: DropdownButtonFormField<String>(
              initialValue: kind ?? '',
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Capability type'),
              items: [
                const DropdownMenuItem(value: '', child: Text('All types')),
                for (final value in kinds)
                  DropdownMenuItem(value: value, child: Text(label(value))),
              ],
              onChanged: (value) => onKind(value == '' ? null : value),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
            child: Text(
              'Parent selection surface · Published configuration',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
          Expanded(
            child: !available || visible.isEmpty
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Text(
                        !available
                            ? 'Capability exposure was not published. Refresh the snapshot to inspect the parent selection surface.'
                            : 'No matching capabilities',
                      ),
                    ),
                  )
                : ListView.builder(
                    itemCount: visible.length,
                    itemBuilder: (context, index) {
                      final row = visible[index];
                      final selected = identity(row) == selectedId;
                      final type = label('${row['kind']}');
                      return Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 2,
                        ),
                        child: ListTile(
                          selected: selected,
                          selectedTileColor: cs.secondaryContainer,
                          selectedColor: cs.onSecondaryContainer,
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12),
                          ),
                          minVerticalPadding: 12,
                          leading: Icon(icon('${row['kind']}')),
                          title: Text(
                            '${row['name']}',
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                          ),
                          subtitle: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const SizedBox(height: 4),
                              DecoratedBox(
                                decoration: BoxDecoration(
                                  color: cs.surfaceContainerHighest,
                                  borderRadius: BorderRadius.circular(6),
                                ),
                                child: Padding(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 8,
                                    vertical: 3,
                                  ),
                                  child: Text(
                                    type,
                                    style: Theme.of(
                                      context,
                                    ).textTheme.labelSmall,
                                  ),
                                ),
                              ),
                              if (row['variant'] != null)
                                Text('${row['variant']}'),
                              if ('${row['description'] ?? ''}'.isNotEmpty)
                                Text(
                                  '${row['description']}',
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                ),
                            ],
                          ),
                          onTap: () => onSelect(row),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}
