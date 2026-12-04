"""RF-20: exportación de listados a CSV o Excel (un listado vacío exporta solo los encabezados)."""
import csv, io
from flask import Response

def exportar(nombre, cabeceras, filas, formato):
    filas = [[("" if v is None else v) for v in f] for f in filas]
    if formato == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook(); ws = wb.active; ws.title = nombre[:30]; ws.append(cabeceras)
        for c in ws[1]: c.font = Font(bold=True)
        for f in filas: ws.append(f)
        for i in range(len(cabeceras)): ws.column_dimensions[chr(65 + i)].width = 22
        b = io.BytesIO(); wb.save(b)
        return Response(b.getvalue(), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename={nombre}.xlsx"})
    b = io.StringIO(); w = csv.writer(b); w.writerow(cabeceras); w.writerows(filas)
    return Response("﻿" + b.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={nombre}.csv"})
