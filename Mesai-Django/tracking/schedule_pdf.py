"""Printable approved common schedule with embedded Turkish-capable fonts."""
import io
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape
import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4,landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,LongTable,TableStyle
from . import domain as d

@lru_cache(maxsize=1)
def register_fonts():
    fonts=Path(reportlab.__file__).parent/'fonts'
    pdfmetrics.registerFont(TTFont('Schedule',str(fonts/'Vera.ttf')))
    pdfmetrics.registerFont(TTFont('ScheduleBold',str(fonts/'VeraBd.ttf')))
    pdfmetrics.registerFontFamily('Schedule',normal='Schedule',bold='ScheduleBold',italic='Schedule',boldItalic='ScheduleBold')

def weekly_pdf(state,week):
    register_fonts();out=io.BytesIO();page=landscape(A4);margin=28
    doc=SimpleDocTemplate(out,pagesize=page,leftMargin=margin,rightMargin=margin,topMargin=56,bottomMargin=36,title='Haftalık çalışma programı',author='Hikmet Tolunay MYO')
    body=ParagraphStyle('Cell',fontName='Schedule',fontSize=9,leading=14,textColor=colors.HexColor('#244367'),spaceAfter=0,wordWrap='CJK')
    heading=ParagraphStyle('Heading',parent=body,fontName='ScheduleBold',fontSize=16,leading=22)
    small=ParagraphStyle('Small',parent=body,fontSize=9,leading=14)
    days=[d.plus(week,i) for i in range(5)];shifts=[x for x in state['shifts'] if x['status']=='approved' and x['date'] in days]
    people=sorted([p for p in state['users'] if p['role']=='employee' and (p['active'] or any(x['userId']==p['id'] for x in shifts))],key=lambda p:p['name'].casefold())
    teams={t['id']:t['name'] for t in state['teams']};labels={'normal':('Normal','#275ca3'),'penalty':('Ceza','#925900'),'makeup':('Telafi','#16734d')}
    clock=lambda m:f'{m//60:02d}:{m%60:02d}'
    date=lambda x:'.'.join(reversed(x.split('-')))
    rows=[[Paragraph('Çalışan / ekip',small)]+[Paragraph('<b>'+name+'</b><br/>'+date(day),small) for name,day in zip(['Pazartesi','Salı','Çarşamba','Perşembe','Cuma'],days)]]
    for person in people:
        name=escape(person['name']);kind='İŞKUR' if person['kind']=='iskur' else 'Kısmi zamanlı'
        row=[Paragraph(f'<b>{name}</b><br/>{kind}<br/>{escape(teams.get(person.get("teamId"),"Ekip atanmamış"))}',body)]
        for day in days:
            slots=sorted([x for x in shifts if x['userId']==person['id'] and x['date']==day],key=lambda x:x['start'])
            lines=[]
            for x in slots:
                label,color=labels.get(x['kind'],('Mesai','#244367'))
                lines.append(f'<font color="{color}"><b>{clock(x["start"])} - {clock(x["end"])}</b><br/>{label}</font>')
            for holiday in state['holidays']:
                if holiday['date']==day:lines.append('<font color="#7e5479">'+escape(holiday['label'])+'</font>')
            row.append(Paragraph('<br/><br/>'.join(lines) or '-',body))
        rows.append(row)
    if not people:rows.append([Paragraph('Henüz çalışan yok.',body)]+[Paragraph('-',body) for _ in days])
    width=page[0]-2*margin;table=LongTable(rows,colWidths=[155]+[(width-155)/5]*5,repeatRows=1,splitByRow=1,splitInRow=1,hAlign='LEFT')
    table.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eaf2ff')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f7faff')]),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#d7e2ef')),('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]))
    def decorate(canvas,doc):
        canvas.saveState();canvas.setFont('ScheduleBold',10);canvas.setFillColor(colors.HexColor('#275ca3'));canvas.drawString(margin,page[1]-29,'HİKMET TOLUNAY MESLEK YÜKSEKOKULU')
        canvas.setFont('Schedule',8);canvas.setFillColor(colors.HexColor('#526a88'));canvas.drawString(margin,19,'Yalnız onaylı programlar | Normal mesai: mavi - Ceza: turuncu - Telafi: yeşil');canvas.drawRightString(page[0]-margin,19,f'Sayfa {doc.page}');canvas.restoreState()
    doc.build([Paragraph('Haftalık çalışma programı',heading),Paragraph(f'{date(week)} - {date(days[-1])}',small),Spacer(1,14),table],onFirstPage=decorate,onLaterPages=decorate)
    return out.getvalue()
