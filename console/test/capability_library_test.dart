import 'package:adkl_console/capability_library.dart';
import 'package:adkl_console/theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test(
    'capability schema rejects unknown versions, kinds and duplicate identities',
    () {
      final row = {
        'id': 'one',
        'name': 'help',
        'owner': 'root',
        'kind': 'skill',
      };
      CapabilityLibrary.validateInventory({
        'capabilities': [row],
      });
      CapabilityLibrary.validateInventory({});
      for (final inventory in [
        {
          'capabilities': [row],
          'capabilitySchemaVersion': 2,
        },
        {
          'capabilities': [
            {...row, 'kind': 'invented'},
          ],
        },
        {
          'capabilities': [
            {...row, 'runtimeKind': 'invented'},
          ],
        },
        {
          'capabilities': [row, row],
        },
        {'capabilities': 'invalid'},
      ]) {
        expect(
          () => CapabilityLibrary.validateInventory(inventory),
          throwsFormatException,
        );
      }
    },
  );
  final rows = [
    {'id': 'a', 'name': 'Billing help', 'kind': 'skill', 'variant': 'Control'},
    {
      'id': 'b',
      'name': 'Billing help',
      'kind': 'workflow',
      'variant': 'Treatment',
    },
    {'id': 'c', 'name': 'Review', 'kind': 'background'},
    {'id': 'd', 'name': 'Lookup', 'kind': 'tool'},
  ];
  for (final dark in [false, true]) {
    testWidgets('M3 type filter, search, variants and selection dark=$dark', (
      t,
    ) async {
      String? kind, selection;
      var query = '';
      await t.pumpWidget(
        MaterialApp(
          theme: dark ? AdklTheme.dark() : AdklTheme.light(),
          home: Scaffold(
            body: SizedBox(
              width: 360,
              child: StatefulBuilder(
                builder: (context, update) => CapabilityLibrary(
                  rows: rows,
                  selectedId: selection,
                  query: query,
                  kind: kind,
                  onSelect: (row) =>
                      update(() => selection = row['id'] as String),
                  onQuery: (value) => update(() => query = value),
                  onKind: (value) => update(() => kind = value),
                ),
              ),
            ),
          ),
        ),
      );
      expect(
        Theme.of(t.element(find.byType(CapabilityLibrary))).useMaterial3,
        isTrue,
      );
      expect(find.text('Control'), findsOneWidget);
      expect(find.text('Treatment'), findsOneWidget);
      await t.tap(find.text('All types'));
      await t.pumpAndSettle();
      await t.tap(find.text('Workflow').last);
      await t.pumpAndSettle();
      expect(find.text('Control'), findsNothing);
      expect(find.text('Treatment'), findsOneWidget);
      await t.tap(find.text('Billing help'));
      await t.pump();
      expect(selection, 'b');
      expect(t.widget<ListTile>(find.byType(ListTile)).selected, isTrue);
      await t.enterText(find.byType(TextField), 'not-found');
      await t.pump();
      expect(find.text('No matching capabilities'), findsOneWidget);
      expect(selection, 'b');
      expect(t.takeException(), isNull);
    });
  }
  testWidgets(
    'old export does not relabel internal tools as direct capabilities',
    (t) async {
      await t.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: CapabilityLibrary(
              rows: const [],
              selectedId: null,
              onSelect: (_) {},
              query: '',
              onQuery: (_) {},
              kind: null,
              onKind: (_) {},
              available: false,
            ),
          ),
        ),
      );
      expect(
        find.textContaining('Capability exposure was not published'),
        findsOneWidget,
      );
      expect(find.byType(ListTile), findsNothing);
    },
  );
  testWidgets('capability rows support keyboard activation', (t) async {
    String? selected;
    await t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: CapabilityLibrary(
            rows: [rows.first],
            selectedId: null,
            onSelect: (row) => selected = row['id'] as String,
            query: '',
            onQuery: (_) {},
            kind: null,
            onKind: (_) {},
          ),
        ),
      ),
    );
    // Search, type selector, then the capability row.
    for (var i = 0; i < 3; i++) {
      await t.sendKeyEvent(LogicalKeyboardKey.tab);
      await t.pump();
    }
    await t.sendKeyEvent(LogicalKeyboardKey.enter);
    await t.pumpAndSettle();
    expect(selected, 'a');
  });
}
