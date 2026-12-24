"""Publish a single public, read-only page, never the research directory."""
from pathlib import Path
from datetime import date
from html import escape
import json, re, os, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

BASE=Path(__file__).resolve().parent
SEARCH="https://krisha.kz/prodazha/kvartiry/astana-esilskij/?das[floor_not_first]=1&das[floor_not_last]=1&das[live.rooms][]=2&das[live.rooms][]=3&das[live.square][from]=50&das[price][to]=35000000"
EMPTY="""<div class="empty"><h2>Поиск по нашим условиям</h2>
<p>Есиль, 2 или 3 комнаты, от 50 м², до 35 млн ₸. Исключены первый и последний этажи. Ремонт и мебель проверяем отдельно.</p>
<a class="button" href="@SEARCH@" target="_blank" rel="noopener noreferrer">Открыть поиск на Krisha.kz</a></div>"""
SELECT="""<select aria-label="Сортировка"><option value="rank">По рекомендации</option><option value="price">Сначала дешевле</option><option value="area">Сначала просторнее</option></select>"""

def render(rows,day):
    cards=[]
    dates=[]
    for x in rows:
        if (not re.fullmatch(r'https://krisha\.kz/a/show/\d+',x['url']) or
            not x.get('checked') or x['checked']>day or x.get('kind')!='sale' or x.get('unavailable') or
            not 0<x['price']<=35000000 or x['rooms'] not in (2,3) or x['area']<50 or
            x.get('condition') not in ('advertised ready','finished')):
            continue
        levels=re.fullmatch(r'(\d+)\s*/\s*(\d+)',str(x.get('floor','')))
        if not levels or not 1<int(levels[1])<int(levels[2]):
            continue
        dates.append(x['checked'])
        reviewed=date.fromisoformat(x['checked']).strftime('%d.%m.%Y')
        note=escape(x.get('public_note',''))
        reasons=[]
        if x.get('locationPoints')==14:
            reasons.append('Рядом с Ботаническим садом' if x.get('zone')!='samal' else 'Рядом с парком Самал')
        elif x.get('locationPoints')==9:
            reasons.append('Южнее Достык')
        if x.get('urgentDeal') is True:
            reasons.append('Срочно, торг')
        if reasons:
            note='<strong>'+' · '.join(reasons)+'</strong><br>'+note
        area,price=float(x['area']),int(x['price'])
        title=escape(' '.join([x['complex'] or '',x['address']]).strip())
        floor=escape(x['floor'])
        year=f" · {int(x['year'])} г." if x.get('year') else ''
        badge='В подборке ранее' if x['checked']<day else ('Добавлено сегодня' if x.get('status')=='New' else 'В подборке ранее')
        unit=f'{price/area:,.0f}'.replace(',',' ')
        furniture='Мебель указана в объявлении' if x['condition']=='advertised ready' else 'Мебель нужно уточнить'
        money=f'{price:,}'.replace(',',' ')
        cards.append(f"""<article data-rooms="{int(x['rooms'])}" data-rank="{len(cards)}" data-price="{price}" data-area="{area}">
<div class="row"><span class="price">{money} ₸</span><span class="tag">{badge}</span></div>
<h2>{title}</h2><p>{int(x['rooms'])}-комн. · {area:g} м² · {floor} этаж{year}</p>
<p class="muted">{unit} ₸/м² · {furniture}</p><p>{note}</p>
<p class="muted">Объявление смотрели {reviewed}</p><a class="button" href="{x['url']}" target="_blank" rel="noopener noreferrer">Открыть на Krisha.kz</a></article>""")
    return ((BASE/'family.html').read_text()
        .replace('@DATE@',date.fromisoformat(max(dates,default=day)).strftime('%d.%m.%Y'))
        .replace('@COUNT@',str(len(cards))).replace('@CONTROL@',SELECT if len(cards)>1 else '')
        .replace('@CARDS@',''.join(cards) or EMPTY).replace('@SEARCH@',escape(SEARCH)))

FEED='https://esil-watch-feed.lovelycandy65537.chatgpt.site/feed'

def read_feed():
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):
            return None
    opener=urllib.request.build_opener(NoRedirect)
    request=urllib.request.Request(FEED, headers={
        'OAI-Sites-Authorization':'Bearer '+os.environ['ESIL_FEED_AUTH']})
    with opener.open(request,timeout=30) as response:
        return json.loads(response.read(512000))

def build(data,day):
    rows=[]
    for x in data['cards']:
        if not re.fullmatch(r'\d{6,12}',x['id']):
            raise ValueError('Invalid listing identifier')
        rows.append(dict(kind='sale',url='https://krisha.kz/a/show/'+x['id'],
            checked=x['checked'],condition='advertised ready' if x['furnished'] else 'finished',
            address=x['address'],complex=x['complex'],price=x['price'],area=x['area'],
            rooms=x['rooms'],year=x['year'],floor=x['floor'],public_note=x['note'],
            locationPoints=x.get('locationPoints'),zone=x.get('zone'),urgentDeal=x.get('urgentDeal'),
            status='New' if x['first']==day else 'Returning'))
    html=render(rows,day)
    if not 1<=len(rows)<=20 or html.count('<article ')!=len(rows) or len({x['url'] for x in rows})!=len(rows):
        raise ValueError('No valid complete snapshot. Keep current deployment.')
    return html

if __name__=='__main__':
    day=datetime.now(ZoneInfo('Asia/Almaty')).date().isoformat()
    data=read_feed()
    html=build(data,day)
    latest=max(x['checked'] for x in data['cards'])
    print(f"Feed version {int(data['version'])}, {len(data['cards'])} cards, last review {date.fromisoformat(latest)}")
    if latest<day:
        print('::warning::No reviewed listings from today. Retaining prior dates.')
    Path('index.html').write_text(html,encoding='utf-8')
