import csv
import io
import textwrap
import zipfile
from xml.sax.saxutils import escape

from django.utils import timezone


HEADERS = ('ID', 'Nom', 'Type', 'Catégorie', 'Date', 'Statut', 'Description')


def _document_values(item):
    return (
        item.id_doc,
        item.nom_doc,
        item.get_type_doc_display(),
        item.get_categorie_display(),
        item.date.strftime('%d/%m/%Y'),
        item.get_statut_display(),
        item.description,
    )


def documents_csv(items):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(HEADERS)
    writer.writerows(_document_values(item) for item in items)
    return '\ufeff' + buffer.getvalue()


def _excel_column(number):
    result = ''
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _xml_text(value):
    text = str(value)
    text = ''.join(
        char for char in text
        if ord(char) in (9, 10, 13)
        or 0x20 <= ord(char) <= 0xD7FF
        or 0xE000 <= ord(char) <= 0xFFFD
        or 0x10000 <= ord(char) <= 0x10FFFF
    )
    return escape(text)


def documents_excel(items):
    rows = [HEADERS, *(_document_values(item) for item in items)]
    sheet_rows = []
    for row_number, values in enumerate(rows, start=1):
        cells = []
        for column_number, value in enumerate(values, start=1):
            reference = f'{_excel_column(column_number)}{row_number}'
            style = '1' if row_number == 1 else '2' if column_number == 2 else '0'
            cells.append(
                f'<c r="{reference}" s="{style}" t="inlineStr"><is><t xml:space="preserve">'
                f'{_xml_text(value)}</t></is></c>'
            )
        row_height = ' ht="28" customHeight="1"' if row_number == 1 else ''
        sheet_rows.append(f'<row r="{row_number}"{row_height}>{"".join(cells)}</row>')

    worksheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:G{len(rows)}"/>'
        '<sheetViews><sheetView workbookViewId="0" showGridLines="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="18"/>'
        '<cols><col min="1" max="1" width="8" customWidth="1"/>'
        '<col min="2" max="2" width="30" customWidth="1"/>'
        '<col min="3" max="3" width="20" customWidth="1"/>'
        '<col min="4" max="4" width="26" customWidth="1"/>'
        '<col min="5" max="5" width="15" customWidth="1"/>'
        '<col min="6" max="6" width="22" customWidth="1"/>'
        '<col min="7" max="7" width="60" customWidth="1"/></cols>'
        f'<sheetData>{"".join(sheet_rows)}</sheetData>'
        f'<autoFilter ref="A1:G{len(rows)}"/></worksheet>'
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Documents" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="3">'
        '<font><sz val="11"/><color rgb="FF1F2937"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><color rgb="FF166534"/><name val="Calibri"/></font>'
        '</fonts>'
        '<fills count="4">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF166534"/>'
        '<bgColor indexed="64"/></patternFill></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFECFDF5"/>'
        '<bgColor indexed="64"/></patternFill></fill>'
        '</fills>'
        '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border><left/><right/><top/><bottom style="thin"><color rgb="FFD1D5DB"/>'
        '</bottom><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="3">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" '
        'applyFont="1" applyFill="1" applyBorder="1">'
        '<alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" '
        'applyFont="1" applyFill="1" applyBorder="1">'
        '<alignment vertical="center" wrapText="1"/></xf>'
        '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/>'
        '</cellStyles></styleSheet>'
    )
    files = {
        '[Content_Types].xml': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '</Types>'
        ),
        '_rels/.rels': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>'
        ),
        'xl/workbook.xml': workbook,
        'xl/_rels/workbook.xml.rels': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
            'Target="styles.xml"/></Relationships>'
        ),
        'xl/worksheets/sheet1.xml': worksheet,
        'xl/styles.xml': styles,
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for filename, contents in files.items():
            archive.writestr(filename, contents.encode('utf-8'))
    return output.getvalue()


def _pdf_literal(value):
    encoded = ' '.join(str(value).split()).encode('cp1252', errors='replace')
    return b'(' + encoded.replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)') + b')'


def _pdf_text(value, x, y, font='F1', size=8, color=(0.12, 0.16, 0.15)):
    red, green, blue = color
    prefix = (
        f'q {red:.3f} {green:.3f} {blue:.3f} rg BT /{font} {size} Tf '
        f'{x:.2f} {y:.2f} Td '
    ).encode('ascii')
    return prefix + _pdf_literal(value) + b' Tj ET Q'


def _pdf_rectangle(x, y, width, height, color):
    red, green, blue = color
    return (
        f'q {red:.3f} {green:.3f} {blue:.3f} rg '
        f'{x:.2f} {y:.2f} {width:.2f} {height:.2f} re f Q'
    ).encode('ascii')


def _pdf_row_border(left, right, y):
    return f'q 0.82 0.87 0.84 RG 0.5 w {left} {y:.2f} m {right} {y:.2f} l S Q'.encode('ascii')


def _wrap_pdf_cell(value, width):
    text = ' '.join(str(value).split()) or '—'
    return textwrap.wrap(
        text,
        width=max(4, int((width - 10) / 4.3)),
        break_long_words=True,
        break_on_hyphens=True,
    ) or ['']


def documents_pdf(items):
    page_width = 842
    margin = 26
    column_widths = (32, 145, 82, 103, 54, 78, 296)
    column_headers = ('ID', 'Nom du document', 'Type', 'Catégorie', 'Date', 'Statut', 'Description')
    green = (0.09, 0.40, 0.25)
    pale_green = (0.93, 0.98, 0.95)
    light_gray = (0.97, 0.98, 0.97)
    table_right = margin + sum(column_widths)
    pages = []
    row_cursor = 0

    def start_page():
        nonlocal row_cursor
        commands = [
            _pdf_text('Rapport des documents municipaux', margin, 565, 'F2', 15, green),
            _pdf_text(
                f'Généré le {timezone.localtime().strftime("%d/%m/%Y %H:%M")} '
                f'| {len(items)} document(s)',
                margin,
                546,
                size=9,
                color=(0.35, 0.40, 0.38),
            ),
            _pdf_rectangle(margin, 500, table_right - margin, 26, green),
        ]
        x = margin
        for header, width in zip(column_headers, column_widths):
            commands.append(_pdf_text(header, x + 5, 509, 'F2', 8, (1, 1, 1)))
            x += width
        pages.append(commands)
        row_cursor = 500

    start_page()
    for item_index, item in enumerate(items):
        values = _document_values(item)
        cell_lines = [
            _wrap_pdf_cell(value, width)
            for value, width in zip(values, column_widths)
        ]
        fragment_count = max(1, (max(map(len, cell_lines)) + 39) // 40)
        for fragment_index in range(fragment_count):
            if fragment_index:
                fragment_values = [
                    f'{values[0]} (suite)',
                    f'{values[1]} (suite)',
                    f'{values[2]} (suite)',
                    f'{values[3]} (suite)',
                    values[4],
                    values[5],
                ]
                fragment_lines = [
                    _wrap_pdf_cell(value, width)
                    for value, width in zip(fragment_values, column_widths)
                ]
                description = cell_lines[6][fragment_index * 40:(fragment_index + 1) * 40]
                if description:
                    description[0] = f'(suite) {description[0]}'
                fragment_lines.append(description)
            else:
                fragment_lines = [lines[:40] for lines in cell_lines]

            row_height = max(map(len, fragment_lines)) * 10 + 8
            if row_cursor - row_height < 32:
                start_page()

            row_bottom = row_cursor - row_height
            fill = pale_green if item_index % 2 == 0 else light_gray
            commands = pages[-1]
            commands.append(_pdf_rectangle(margin, row_bottom, table_right - margin, row_height, fill))
            x = margin
            for column_index, (lines, width) in enumerate(zip(fragment_lines, column_widths)):
                for line_index, line in enumerate(lines):
                    commands.append(
                        _pdf_text(
                            line,
                            x + 5,
                            row_cursor - 12 - (line_index * 10),
                            'F2' if column_index == 1 else 'F1',
                            8,
                            green if column_index == 1 else (0.12, 0.16, 0.15),
                        )
                    )
                x += width
            commands.append(_pdf_row_border(margin, table_right, row_bottom))
            row_cursor = row_bottom

    for page_number, commands in enumerate(pages, start=1):
        commands.append(
            _pdf_text(
                f'Page {page_number} / {len(pages)}',
                page_width - 82,
                14,
                size=8,
                color=(0.40, 0.45, 0.42),
            )
        )

    objects = {
        1: b'<< /Type /Catalog /Pages 2 0 R >>',
        3: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
        4: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
    }
    page_ids = []
    next_id = 5
    for page_commands in pages:
        page_id, content_id = next_id, next_id + 1
        next_id += 2
        page_ids.append(page_id)
        stream = b'\n'.join(page_commands)
        objects[page_id] = (
            f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] '
            f'/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>'
        ).encode('ascii')
        objects[content_id] = (
            f'<< /Length {len(stream)} >>\nstream\n'.encode('ascii')
            + stream + b'\nendstream'
        )
    objects[2] = (
        f'<< /Type /Pages /Kids [{" ".join(f"{page_id} 0 R" for page_id in page_ids)}] '
        f'/Count {len(page_ids)} >>'
    ).encode('ascii')

    output = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0] * (max(objects) + 1)
    for object_id in sorted(objects):
        offsets[object_id] = len(output)
        output.extend(f'{object_id} 0 obj\n'.encode('ascii'))
        output.extend(objects[object_id])
        output.extend(b'\nendobj\n')

    xref_offset = len(output)
    output.extend(f'xref\n0 {len(offsets)}\n'.encode('ascii'))
    output.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        output.extend(f'{offset:010} 00000 n \n'.encode('ascii'))
    output.extend(
        f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n'
        f'startxref\n{xref_offset}\n%%EOF\n'.encode('ascii')
    )
    return bytes(output)
