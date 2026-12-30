# SPDX-FileCopyrightText: 2026 NoOneExceptEnderk
# SPDX-License-Identifier: GPL-3.0-only
"""Both Tools entries navigate the same current-project calculation report."""
import unittest
from unittest.mock import patch

import bom
import calculation_reader
import engineering
import geometry
import test_workspace_theme_preferences as fixture
import tool_documents
from gi.repository import Gtk
from gui_workflow import _descendants
from test_interference_gui import pump, wait_until


def text(reader):
    return '\n'.join(widget.get_text() for widget in _descendants(reader.window) if isinstance(widget, Gtk.Label))


class ReadingTests(unittest.TestCase):
    setUpClass = classmethod(fixture.WorkspaceThemePreferencesTests.setUpClass.__func__)
    setUp = fixture.WorkspaceThemePreferencesTests.setUp
    close_apps = fixture.WorkspaceThemePreferencesTests.close_apps
    launch = fixture.WorkspaceThemePreferencesTests.launch

    def test_motion_pages_use_actual_outputs_even_for_member_based_stages(self):
        for family in geometry.FAMILIES:
            with self.subTest(family=family):
                design = geometry.generate(family, geometry.editor_defaults(family))
                original = engineering.report_text(design)
                pages = calculation_reader.chapters(design, 'it', original)
                self.assertEqual(pages[-1][0].title, original)
                self.assertTrue(all(pages))
                values = [row.value for row in pages[1]]
                if family == 'planetary':
                    self.assertIn('125 giri/min', values)
                if family == 'cycloidal':
                    self.assertIn('-33,33 giri/min', values)
                if family == 'differential':
                    self.assertIn('-256 giri/min', values)
                    self.assertNotIn('N·m', ' '.join(values))

    def project(self, app, family='parallel', **settings):
        parameters = dict(geometry.editor_defaults(family), **settings)
        app.load_config_data(dict(format='solidcraft-riduttori/1', family=family, parameters=parameters))
        app.language.change('it')
        self.assertTrue(wait_until(lambda: app.design and not app.pending and not app._geometry_waiting))

    def open(self, app, notes=False):
        app.tools.menu.set_active(True)
        app.tools.command_buttons[-1 if notes else -2].emit('clicked')
        self.assertIsNotNone(getattr(app, 'reader_window', None), 'A shared indexed reader is required')
        reader = app.reader_window.reader
        self.assertTrue(wait_until(lambda: reader.window.get_mapped()))
        return reader

    def test_one_body_in_the_open_toothing_chapter(self):
        app = self.launch()
        self.project(app, 'spur')
        token, original = app.document.token, engineering.report_text(app.design)
        r = self.open(app)
        r.index[2].emit('clicked')
        for language, count in (('en', '1 body'), ('ru', '1 тело'), ('it', '1 corpo'), ('en', '1 body')):
            with self.subTest(language=language):
                app.language.change(language)
                self.assertIn(count, text(r).splitlines())
                self.assertEqual((r.chapter, app.document.token), (2, token))
                self.assertEqual(r.pages[4][0].title, original)

    def test_toothing_and_construction_counts_use_local_word_order_and_punctuation(self):
        for family, value, russian, chinese in (
                ('planetary', 'Число зубьев: 18',
                 'Позиций для подбора по каталогу: 2. В CAD нужно определить 1 сопряжение.',
                 '2 项待按目录选型。1 个接口待在 CAD 中定义。'),
                ('cycloidal', 'Тел: 11',
                 '1 позиция для подбора по каталогу. Сопряжений для проработки в CAD: 2.',
                 '1 项待按目录选型。2 个接口待在 CAD 中定义。')):
            design = geometry.generate(family, geometry.editor_defaults(family))
            original = engineering.report_text(design)
            for language, choices in (('ru', russian), ('zh-CN', chinese)):
                pages = calculation_reader.chapters(design, language, original)
                with self.subTest(family=family, language=language, chapter='construction'):
                    for page in (pages[0], pages[3]):
                        self.assertEqual([row.detail for row in page if row.link == 'bom'], [choices])
                if language == 'ru':
                    with self.subTest(family=family, chapter='toothing'):
                        self.assertIn(value, [row.value for row in pages[2]])

    def test_summary_is_linked_to_current_design_and_teeth_open_real_metrology(self):
        app = self.launch()
        self.project(app)
        token = app.document.token
        r = self.open(app)
        self.assertEqual(r.chapter, 0)
        self.assertEqual(set(r.links), {'backlash', 'interference', 'bom'})
        self.assertIn('2 interfacce', text(r))
        self.assertIn('0,15 mm', text(r))
        r.index[2].emit('clicked')
        self.assertIn('15,250402 mm', text(r))
        self.assertIn('Wildhaber W3', text(r))
        self.assertIn('teoriche', text(r))
        r.links['gear_measurement'].emit('clicked')
        self.assertTrue(wait_until(lambda: app.tools.active == 'gear_measurement'))
        self.assertFalse(r.window.get_visible())
        self.assertEqual(app.document.token, token)

    def test_open_reader_reindexes_the_localized_pages_without_editing_the_query(self):
        app = self.launch()
        self.project(app)
        r = self.open(app)
        token, state = app.document.token, app.project_snapshot()
        query = '  0,15 mm '
        r.search.set_text(query)
        self.assertTrue(r.hits)
        r.search.select_region(2, 6)
        with patch.object(engineering, 'report_text', wraps=engineering.report_text) as report, \
                patch.object(bom, 'presentation', wraps=bom.presentation) as inventory:
            for code, title, button, distance in (
                    ('en', 'Calculation report', 'Copy all', 'Centre distance'),
                    ('it', 'Rapporto di calcolo', 'Copia tutto', 'Interasse'),
                    ('es', 'Informe de cálculo', 'Copiar todo', 'Distancia entre ejes'),
                    ('it', 'Rapporto di calcolo', 'Copia tutto', 'Interasse')):
                with self.subTest(language=code):
                    app.language.change(code)
                    app.language.refresh()
                    self.assertIs(app.reader_window, r.window)
                    self.assertIs(app.design, r.design)
                    self.assertEqual((app.document.token, app.project_snapshot()), (token, state))
                    self.assertEqual((r.chapter, r.before), (0, 0))
                    self.assertEqual(r.search.get_text(), query)
                    self.assertEqual(r.search.get_selection_bounds(), (2, 6))
                    self.assertIn(distance, text(r))
                    self.assertEqual(r.window.get_title(), title)
                    self.assertEqual(r.copy.get_label(), button)
                    self.assertEqual(bool(r.hits), code == 'it')
                    if code == 'en':
                        self.assertEqual(r.count.get_text(), 'No results')
                        self.assertEqual(r.heading.get_text(), 'Summary')
                        self.assertEqual(r.index[2].get_child().get_text(), '03   Toothing')
                        self.assertEqual(r.links['bom'].get_label(), 'Open bill of materials')
                        self.assertEqual(r.search.get_placeholder_text(), 'Search all chapters and original text…')
                        self.assertEqual(r.next.get_tooltip_text(), 'Next')
                        self.assertIn('0.15 mm', text(r))
                    elif code == 'it':
                        self.assertIn('1 / ', r.count.get_text())
                        self.assertEqual(r.heading.get_text(), 'Sintesi')
                        self.assertEqual(r.save.get_label(), 'Salva TXT')
                        self.assertIn('Apri Distinta', text(r))
            report.assert_not_called()
            inventory.assert_not_called()

    def test_search_does_not_jump_to_the_english_original_when_a_localized_hit_disappears(self):
        app = self.launch()
        self.project(app)
        r = self.open(app)
        app.language.change('en')
        r.search.set_text('Centre distance')
        self.assertEqual(r.chapter, 0)
        app.language.change('it')
        self.assertEqual(r.chapter, 0)
        self.assertTrue(r.hits)
        self.assertTrue(all(hit.chapter == 4 for hit in r.hits))
        self.assertTrue(r.count.get_text().startswith('0 / '))
        r.previous.emit('clicked')
        self.assertEqual(r.chapter, 4)
        hit = r.hits[r.cursor]
        self.assertEqual(hit, r.hits[-1])
        app.language.change('en')
        self.assertEqual(r.hits[r.cursor], hit)
        self.assertEqual(tuple(i.get_offset() for i in r.buffer.get_selection_bounds()), (hit.start, hit.end))
        r.next.emit('clicked')
        self.assertEqual(r.chapter, 0)

    def test_change_in_matches_on_one_line_waits_for_navigation_or_the_original_language(self):
        app = self.launch()
        self.project(app)
        r = self.open(app, True)
        topic = next(i for i, row in enumerate(r.pages[3]) if 'radiale 18,2' in row.detail)
        r.search.set_text('1')
        for language, other, position, button, target in (
                ('it', 'en', 'radiale 1', r.next, 0), ('en', 'it', 'Mesh 1', r.previous, -1)):
            with self.subTest(language=language):
                app.language.change(language)
                start = r.pages[3][topic].detail.index(position) + len(position) - 1
                index = next(i for i, hit in enumerate(r.hits)
                             if (hit.chapter, hit.row, hit.field, hit.start) == (3, topic, 'detail', start))
                r.advance(index - r.cursor)
                detail = r.labels[topic, 'detail']
                self.assertIsNotNone(detail.get_attributes())
                app.language.change(other)
                self.assertEqual(r.chapter, 3)
                self.assertTrue(r.topics[topic].get_expanded())
                self.assertEqual(r.count.get_text(), f'0 / {len(r.hits)}')
                self.assertIsNone(detail.get_attributes())
                r.topics[topic].set_expanded(False)
                r.topics[topic].set_expanded(True)
                self.assertEqual(r.count.get_text(), f'0 / {len(r.hits)}')
                self.assertIsNone(detail.get_attributes())
                app.language.change(language)
                self.assertEqual(r.count.get_text(), f'{index+1} / {len(r.hits)}')
                offset = len(detail.get_text()[:start].encode())
                self.assertEqual({(attr.start_index, attr.end_index)
                                  for attr in detail.get_attributes().get_attributes()}, {(offset, offset + 1)})
                app.language.change(other)
                button.emit('clicked')
                self.assertGreaterEqual(r.cursor, 0)
                self.assertEqual(r.hits[r.cursor], r.hits[target])

    def test_language_keeps_the_bearing_count_and_an_independent_manual_selection(self):
        app = self.launch()
        self.project(app, hardware_mode='standard', bearing_mode='shaft', bearing='608')
        r = self.open(app, True)
        topic = next(i for i, row in enumerate(r.pages[3]) if row.title == 'Requisiti di montaggio')
        italian = r.pages[3][topic].detail
        bearing = italian.index('2 cuscinetti NSK 608')
        r.search.set_text('2')
        r.advance(next(i for i, hit in enumerate(r.hits)
                       if (hit.chapter, hit.row, hit.field, hit.start) == (3, topic, 'detail', bearing)))
        detail = r.labels[topic, 'detail']
        self.assertTrue(r.topics[topic].get_expanded())
        self.assertEqual(italian.count('NSK 608'), 2)
        for find in (str.index, str.rindex):
            start = find(italian, 'NSK 608')
            detail.select_region(start, start + len('NSK 608'))
            for code, equipment in (('en', '2 bearings NSK 608'), ('it', '2 cuscinetti NSK 608'),
                                    ('zh-CN', '2 个轴承 NSK 608'), ('it', '2 cuscinetti NSK 608')):
                app.language.change(code)
                current = detail.get_text()
                with self.subTest(language=code, selected=start, check='selection'):
                    selected, a, b = detail.get_selection_bounds()
                    self.assertTrue(selected)
                    self.assertEqual(current[a:b], 'NSK 608')
                    self.assertEqual(a, find(current, 'NSK 608'))
                with self.subTest(language=code, selected=start, check='search'):
                    self.assertGreaterEqual(r.cursor, 0)
                    hit = r.hits[r.cursor]
                    self.assertEqual((hit.chapter, hit.row, hit.field), (3, topic, 'detail'))
                    self.assertEqual(hit.start, current.index(equipment))
                    offset = len(current[:hit.start].encode())
                    self.assertEqual({(attr.start_index, attr.end_index)
                                      for attr in detail.get_attributes().get_attributes()}, {(offset, offset + 1)})

    def test_selection_of_repeated_text_stays_in_its_line_or_falls_back_to_bounded_columns(self):
        label = Gtk.Label(label='A\nLeft: Ø8, Ø8\nB: Ø8', selectable=True)
        start = label.get_text().index('Ø8\n')
        label.select_region(start, start + 2)
        tool_documents.update_label(label, 'Heading\nGauche: Ø8, Ø8\nB: Ø8')
        self.assertEqual(label.get_selection_bounds(), (True, 20, 22))
        # A shorter replacement cannot supply that occurrence. Do not select the
        # remaining diameter or carry the end of the range onto the next line.
        tool_documents.update_label(label, 'A\nØ8: 123456789\nB: Ø8')
        self.assertEqual(label.get_selection_bounds(), (True, 14, 15))
        # A range over two lines also follows the lines if its heading grows.
        label.select_region(12, 17)
        tool_documents.update_label(label, 'Heading\nØ8: 123456789\nB: Ø8')
        self.assertEqual(label.get_selection_bounds(), (True, 18, 23))

    def test_manual_selection_can_overlap_a_search_match_in_a_bearing_code(self):
        app = self.launch()
        self.project(app, hardware_mode='standard', bearing_mode='shaft', bearing='6000')
        r = self.open(app, True)
        # The catalogue note can also mention NSK 6000. Select the count in the mounting instructions.
        topic = next(i for i, row in enumerate(r.pages[3]) if '2 cuscinetti NSK 6000' in row.detail)
        r.search.set_text('00')
        r.advance(next(i for i, hit in enumerate(r.hits)
                       if (hit.chapter, hit.row, hit.field) == (3, topic, 'detail')))
        detail = r.labels[topic, 'detail']
        for code in ('en', 'it', 'zh-CN'):
            with self.subTest(language=code):
                start = detail.get_text().index('NSK 6000') + len('NSK 60')
                detail.select_region(start, start + 2)
                app.language.change(code)
                first = detail.get_text().index('NSK 6000') + len('NSK 6')
                # Search finds only the first pair; the user selected the second.
                self.assertEqual([hit.start for hit in r.hits
                                  if (hit.chapter, hit.row, hit.field) == (3, topic, 'detail')
                                  and first <= hit.start < first + 3], [first])
                self.assertEqual(detail.get_selection_bounds(), (True, first + 1, first + 3))

    def test_single_letter_selection_keeps_its_position_in_a_repetition(self):
        label = Gtk.Label(label='A: xxx', selectable=True)
        label.select_region(4, 5)
        tool_documents.update_label(label, 'Alpha: xxx')
        self.assertEqual(label.get_selection_bounds(), (True, 8, 9))

    def test_collapsing_a_note_only_deactivates_a_hit_inside_its_detail(self):
        app = self.launch()
        self.project(app)
        r = self.open(app, True)
        r.search.set_text('radiale 18,2')
        self.assertEqual(r.count.get_text(), '1 / 1')
        topic = r.hits[0].row
        r.topics[topic].set_expanded(False)
        self.assertEqual(r.count.get_text(), '0 / 1')
        self.assertIsNone(r.labels[topic, 'detail'].get_attributes())
        r.topics[topic].set_expanded(True)
        self.assertEqual(r.count.get_text(), '1 / 1')
        self.assertIsNotNone(r.labels[topic, 'detail'].get_attributes())
        r.topics[topic].set_expanded(False)
        r.next.emit('clicked')
        self.assertTrue(r.topics[topic].get_expanded())
        self.assertEqual(r.count.get_text(), '1 / 1')
        next(widget for i, widget in r.topics.items() if i != topic).set_expanded(True)
        self.assertFalse(r.topics[topic].get_expanded())
        self.assertEqual(r.count.get_text(), '0 / 1')
        r.search.set_text(r.pages[3][topic].title)
        self.assertEqual(r.hits[r.cursor].field, 'title')
        r.topics[topic].set_expanded(False)
        self.assertEqual(r.count.get_text(), f'1 / {len(r.hits)}')
        self.assertIsNotNone(r.labels[topic, 'title'].get_attributes())

    def test_new_translation_hit_waits_for_navigation_before_opening_a_note(self):
        app = self.launch()
        self.project(app, shaft_bushing='GSM-0810-05')
        app.language.change('en')
        r = self.open(app, True)
        r.search.set_text('accoppiamenti nelle sedi')
        self.assertEqual(r.count.get_text(), 'No results')
        opened = next(i for i, topic in r.topics.items() if topic.get_expanded())
        app.language.change('it')
        self.assertEqual(len(r.hits), 1)
        hit = r.hits[0]
        self.assertEqual(r.chapter, 3)
        self.assertTrue(r.topics[opened].get_expanded())
        self.assertFalse(r.topics[hit.row].get_expanded())
        self.assertEqual(r.count.get_text(), '0 / 1')
        self.assertIsNone(r.labels[hit.row, hit.field].get_attributes())
        r.next.emit('clicked')
        self.assertTrue(r.topics[hit.row].get_expanded())
        self.assertEqual(r.count.get_text(), '1 / 1')
        app.language.change('en')
        self.assertEqual(r.count.get_text(), 'No results')
        app.language.change('it')
        self.assertEqual(r.count.get_text(), '1 / 1')
        self.assertTrue(r.topics[hit.row].get_expanded())
        self.assertEqual(r.hits[r.cursor], hit)
        r.topics[hit.row].set_expanded(False)
        app.language.change('en')
        app.language.change('it')
        self.assertFalse(r.topics[hit.row].get_expanded())
        self.assertEqual(r.count.get_text(), '0 / 1')
        r.previous.emit('clicked')
        self.assertTrue(r.topics[hit.row].get_expanded())

    def test_language_preserves_open_note_and_original_text_selection_and_scroll(self):
        app = self.launch()
        self.project(app)
        r = self.open(app, True)
        original = engineering.report_text(app.design).encode()
        topic = next(i for i, row in enumerate(r.pages[3]) if row.title == 'Requisiti di montaggio')
        r.topics[topic].set_expanded(True)
        detail = r.topics[topic].get_child().get_first_child()
        detail.select_region(0, 5)
        app.language.change('en')
        self.assertEqual(r.window.get_title(), 'Model notes')
        self.assertTrue(r.topics[topic].get_expanded())
        self.assertEqual(detail.get_selection_bounds(), (True, 0, 5))
        self.assertIn('Base shafts without keys or stops.', text(r))
        r.search.set_text('NOMINAL CALCULATION REPORT')
        adjust = r.scroll.get_vadjustment()
        self.assertTrue(wait_until(lambda: r.chapter == 4 and r.view.get_mapped()
                                   and adjust.get_upper() - adjust.get_page_size() >= 180))
        r.buffer.select_range(r.buffer.get_iter_at_offset(8), r.buffer.get_iter_at_offset(24))
        adjust.set_value(180)
        self.assertEqual(adjust.get_value(), 180)
        r.copy.emit('clicked')
        app.language.change('it')
        pump(.2)
        self.assertEqual((r.chapter, r.before), (4, 3))
        self.assertEqual(r.status.get_text(), 'Testo copiato')
        self.assertEqual(r.heading.get_text(), 'Testo integrale')
        self.assertEqual(r.buffer.get_text(*r.buffer.get_bounds(), True).encode(), original)
        self.assertEqual(tuple(i.get_offset() for i in r.buffer.get_selection_bounds()), (8, 24))
        self.assertEqual(adjust.get_value(), 180)
        copied = []
        r.window.get_clipboard().read_text_async(None, lambda cb, result: copied.append(cb.read_text_finish(result)))
        self.assertTrue(wait_until(lambda: copied))
        self.assertEqual(copied[0].encode(), original)
        r.search.set_text('')
        self.assertEqual(r.chapter, 3)

    def test_txt_action_is_fully_visible_after_copy_at_large_text_size(self):
        app = self.launch()
        self.project(app)
        app.text_size.set_selected(2)
        r = self.open(app)
        r.copy.emit('clicked')
        pump(.25)
        ok, rect = r.save.compute_bounds(r.window)
        self.assertTrue(ok and r.save.get_mapped())
        self.assertGreater(rect.get_height(), 20)
        self.assertLessEqual(rect.get_y() + rect.get_height(), r.window.get_height())
        self.assertTrue(r.status.get_text())

    def test_notes_search_expands_the_matching_topic_and_preserves_original_english(self):
        app = self.launch()
        self.project(app, shaft_bushing='GSM-0810-05')
        r = self.open(app, True)
        self.assertEqual(r.chapter, 3)
        self.assertIn('Ipotesi e limiti', text(r))
        r.search.set_text('ACcoppiamenti nelle sedi')
        self.assertTrue(wait_until(lambda: r.hits))
        self.assertEqual(len(r.hits), 1)
        self.assertTrue(r.topics[r.hits[0].row].get_expanded())
        self.assertIn('Boccole dell’albero', text(r))
        self.assertEqual(r.original, engineering.report_text(app.design))
        r.search.set_text('NOMINAL CALCULATION REPORT')
        self.assertTrue(wait_until(lambda: r.chapter == 4))
        self.assertTrue(r.buffer.get_selection_bounds())
        self.assertEqual(r.buffer.get_text(*r.buffer.get_bounds(), True), r.original)
        r.copy.emit('clicked')
        copied = []
        r.window.get_clipboard().read_text_async(None, lambda cb, result: copied.append(cb.read_text_finish(result)))
        self.assertTrue(wait_until(lambda: copied))
        self.assertEqual(copied, [r.original])
        r.search.set_text('')
        self.assertTrue(wait_until(lambda: r.chapter == 3))
        r.links['bom'].emit('clicked')
        self.assertTrue(wait_until(lambda: app.bom_window and app.bom_window.bom.rows))
        c = app.bom_window.bom
        self.assertEqual(c.rows[0].bom_item['quantity'], 2)
        self.assertIn('Shaft bushings: align', c.report)
        self.assertEqual(c.report, bom.as_text(bom.build(app.design)))
        c.window.close()

    def test_open_reports_and_bills_cannot_outlive_a_replaced_document(self):
        app = self.launch()
        self.project(app)
        r = self.open(app)
        self.project(app, 'rack')
        self.assertFalse(r.window.get_visible())
        r = self.open(app)
        self.assertNotIn('backlash', r.links)
        r.index[1].emit('clicked')
        self.assertIn('mm/s', text(r))
        r.index[0].emit('clicked')
        r.links['bom'].emit('clicked')
        window = app.bom_window
        self.project(app)
        self.assertFalse(window.get_visible())

    def test_generated_equipment_is_counted_by_physical_member(self):
        for values in (dict(hardware_mode='standard', bearing_mode='shaft', bearing='608'),
                       dict(hardware_mode='standard', output_bore=7, io_scheme='reverse')):
            d = geometry.generate('parallel', values)
            rows = bom.presentation(d)['rows']
            text = tool_documents.mounting(d, rows, 'it')
            self.assertIn('Pignone: 1 linguetta, 2 anelli esterni', text)
            if values.get('bearing'):
                self.assertEqual(text.count('2 cuscinetti NSK 608'), 2)
                self.assertIn('Ruota: 1 linguetta, 2 anelli esterni', text)
            else:
                self.assertIn('Ruota: nessuna linguetta, nessun anello esterno', text)
                self.assertEqual(text.count('Ø 7 mm'), 2)

    def test_mounting_uses_each_shaft_bearing_count_and_literal_code(self):
        design = geometry.generate('parallel', dict(bearing_mode='shaft', bearing='608'))
        rows = bom.presentation(design)['rows']
        with self.subTest(language='zh-CN', quantity=2):
            lines = tool_documents.mounting(design, rows, 'zh-CN').splitlines()
            self.assertIn('小齿轮：无键、无轴用挡圈、2 个轴承 NSK 608。', lines)
            self.assertIn('大齿轮：无键、无轴用挡圈、2 个轴承 NSK 608。', lines)
        # The catalogue normally generates two per shaft. Supply a single pinion bearing.
        rows = [dict(row, quantity=1, indices=row['indices'][:1]) if row['kind'] == 'pinion_bearing' else row
                for row in rows]
        for language, pinion, wheel in (('en', '1 bearing NSK 608', '2 bearings NSK 608'),
                                        ('it', '1 cuscinetto NSK 608', '2 cuscinetti NSK 608'),
                                        ('ru', '1 подшипник NSK 608', 'подшипники: 2 NSK 608'),
                                        ('zh-CN', '小齿轮：无键、无轴用挡圈、1 个轴承 NSK 608。',
                                         '大齿轮：无键、无轴用挡圈、2 个轴承 NSK 608。')):
            with self.subTest(language=language):
                lines = [line for line in tool_documents.mounting(design, rows, language).splitlines()
                         if 'NSK 608' in line]
                self.assertEqual(len(lines), 2)
                self.assertIn(pinion, lines[0])
                self.assertIn(wheel, lines[1])

    def test_chinese_mounting_punctuates_requirements_and_preserves_catalogue_sizes(self):
        design = geometry.generate('parallel', dict(hardware_mode='standard', width=8, output_bore=7.5))
        lines = tool_documents.mounting(design, bom.presentation(design)['rows'], 'zh-CN').splitlines()
        for requirement in ('基本型轴，无键或限位件。完善支承、轴承、紧固件和箱体的设计。',
                            '小齿轮 · 安装键所需的最小轮毂长度：9 mm。',
                            '大齿轮 · 目录中无此规格的键 · Ø 7.5 mm (6, 8, 10, 12 mm)。',
                            '大齿轮 · 无可用的轴用挡圈 · Ø 7.5 mm · 2 个位置。'):
            with self.subTest(requirement=requirement):
                self.assertEqual(lines.count(requirement), 1)

    def test_case_insensitive_search_goes_backwards_and_resets_to_the_manual_chapter(self):
        app = self.launch()
        self.project(app)
        r = self.open(app)
        r.index[1].emit('clicked')
        r.search.set_text('pignone')
        self.assertTrue(wait_until(lambda: len(r.hits) > 1))
        r.previous.emit('clicked')
        self.assertEqual(r.cursor, len(r.hits)-1)
        r.search.emit('activate')
        self.assertEqual(r.cursor, 0)
        r.search.set_text('no_such_heading_83')
        self.assertTrue(wait_until(lambda: not r.hits))
        self.assertIn('Nessun risultato', r.count.get_text())
        r.search.set_text('')
        self.assertTrue(wait_until(lambda: r.chapter == 1))
        r.window.close()
