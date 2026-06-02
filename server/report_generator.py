import io
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.lib.units import inch

def generar_pdf_accesos(data_accesos, fecha_reporte):
    """
    Genera un archivo PDF en memoria con el reporte de accesos.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), rightMargin=0.5*inch, leftMargin=0.5*inch, topMargin=0.5*inch, bottomMargin=0.5*inch)
    
    story = []
    styles = getSampleStyleSheet()
    
    # Título
    titulo = f"Reporte de Accesos Vehiculares - {fecha_reporte.strftime('%d de %B de %Y')}"
    story.append(Paragraph(titulo, styles['h1']))
    story.append(Spacer(1, 0.2*inch))
    
    # Preparar datos para la tabla
    header = ["Hora", "Placa", "Tipo", "Nombre / Info Adicional", "Autorizado", "Motivo Denegación"]
    table_data = [header]

    for registro in data_accesos:
        hora = registro.get('hora_entrada').strftime('%H:%M:%S') if registro.get('hora_entrada') else 'N/A'
        placa = registro.get('placa_detectada', 'N/A')
        tipo = registro.get('tipo', 'N/A')
        
        info = registro.get('info_adicional', {})
        nombre = info.get('nombre', '')
        rol = info.get('rol', '')
        info_str = f"{nombre} ({rol})" if rol else nombre

        autorizado = "Sí" if registro.get('fue_autorizado') else "No"
        motivo = registro.get('motivo_denegacion', '')

        table_data.append([hora, placa, tipo, info_str, autorizado, motivo])

    if len(table_data) <= 1:
        story.append(Paragraph("No se encontraron registros para esta fecha.", styles['Normal']))
    else:
        # Crear la tabla
        table = Table(table_data, colWidths=[1*inch, 1.2*inch, 1.5*inch, 3*inch, 0.8*inch, 2.5*inch])
        
        # Estilo de la tabla
        style = TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ])
        table.setStyle(style)
        story.append(table)

    doc.build(story)
    
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes