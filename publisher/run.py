"""Publish a single public, read-only page, never the research directory."""
from pathlib import Path
from datetime import date
from html import escape
import json, re, os, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

BASE=Path(__file__).resolve().parent
SEARCH="https://krisha.kz/map/prodazha/kvartiry/astana-esilskij/?das[_sys.hasphoto]=1&das[flat.priv_dorm]=2&das[floor_not_first]=1&das[floor_not_last]=1&das[live.rooms][0]=2&das[live.rooms][1]=3&das[live.square][from]=45&das[mortgage]=0&das[price][to]=36000000&zoom=13&lat=51.096604&lon=71.4199&areas=p51.095512,71.386029,51.105474,71.386984,51.112772,71.390098,51.115396,71.397432,51.122048,71.40829,51.123123,71.422398,51.117991,71.440856,51.101012,71.452263,51.090771,71.453964,51.087439,71.451721,51.084931,71.44623,51.078885,71.443686,51.073644,71.438099,51.070322,71.431354,51.070105,71.425605,51.077476,71.408639,51.083571,71.398505,51.092263,71.386564,51.097489,71.385835"
values=list(map(float,SEARCH.split('areas=p')[1].split(',')))
polygon=list(zip(values[::2],values[1::2]))
def inside(x):
    lat,lon=x.get('lat'),x.get('lon')
    if not all(isinstance(v,(int,float)) for v in (lat,lon)):
        return False
    return sum((a>lat)!=(c>lat) and lon<b+(d-b)*(lat-a)/(c-a)
               for (a,b),(c,d) in zip(polygon,polygon[1:]+polygon[:1]))%2==1
EMPTY="""<div class="empty"><h2>Поиск по нашим условиям</h2>
<p>Есиль, 2 или 3 комнаты, от 45 м², до 36 млн ₸. Исключены первый и последний этажи. Ремонт и мебель проверяем отдельно.</p>
<a class="button" href="@SEARCH@" target="_blank" rel="noopener noreferrer">Открыть поиск на Krisha.kz</a></div>"""
SELECT="""<select aria-label="Сортировка"><option value="rank">По рекомендации</option><option value="price">Сначала дешевле</option><option value="area">Сначала просторнее</option></select>"""

def render(rows,day):
    cards=[]
    dates=[]
    for x in rows:
        if (not re.fullmatch(r'https://krisha\.kz/a/show/\d+',x['url']) or
            not x.get('checked') or x['checked']>day or x.get('kind')!='sale' or x.get('unavailable') or
            not 0<x['price']<=36000000 or x['rooms'] not in (2,3) or x['area']<45 or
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
        if x['url'].split('/')[-1] in {'1018266399','1018312087','1018286863'} and x['checked']<='2026-12-24':
            badge='Возможно, в архиве'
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
        if not inside(x): continue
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
