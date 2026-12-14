from decimal import Decimal
from io import BytesIO
from urllib.parse import quote

from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def table_workbook(filename, identity, groups, rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Суммарная книга'
    width = len(identity) + sum(len(labels) for _, labels in groups)
    sheet.freeze_panes = f'{get_column_letter(len(identity)+1)}3'
    for index, label in enumerate(identity, 1):
        sheet.cell(1, index, label)
        sheet.merge_cells(start_row=1, start_column=index, end_row=2, end_column=index)
    index = len(identity)+1
    for group, labels in groups:
        if group:
            sheet.cell(1, index, group)
            if len(labels)>1:
                sheet.merge_cells(start_row=1, start_column=index, end_row=1, end_column=index+len(labels)-1)
            for column, label in enumerate(labels, index):
                sheet.cell(2, column, label)
        else:
            for column, label in enumerate(labels, index):
                sheet.cell(1, column, label)
                sheet.merge_cells(start_row=1, start_column=column, end_row=2, end_column=column)
        index += len(labels)
    edge = Side(style='thin', color='DCE4ED')
    border = Border(left=edge,right=edge,top=edge,bottom=edge)
    for row in sheet.iter_rows(min_row=1,max_row=2,max_col=width):
        for cell in row:
            cell.fill = PatternFill('solid', fgColor='EDF3F8')
            cell.font = Font(bold=True, color='12314D')
            cell.alignment = Alignment(horizontal='center',vertical='center',wrap_text=True)
            cell.border = border
    for index in range(1,width+1):
        sheet.column_dimensions[get_column_letter(index)].width = 22 if index<=len(identity) else 18
    sheet.row_dimensions[1].height=30
    sheet.row_dimensions[2].height=48
    wrap=Alignment(vertical='top',wrap_text=True)
    for row_index, record in enumerate(rows,3):
        for column, value in enumerate(record,1):
            cell=sheet.cell(row_index,column,value)
            if isinstance(value,str):
                cell.data_type='s'
                cell.alignment=wrap
            if isinstance(value,Decimal):
                cell.number_format='0.00'
            cell.border=border
    output=BytesIO()
    workbook.save(output)
    return Response(output.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': "attachment; filename*=UTF-8''"+quote(filename)})
