"""Bounded per-guild customization of known, non-sensitive permanent boards."""
import base64
import binascii
import io
import re
import textwrap
from aiohttp import web
from PIL import Image, ImageOps
import bunker_access as access
import bunker_config as config
from bunker_roles import admin

PANELS = {
    'управление': ('Командный центр', ['alarm','review','support.queue','support.stats.7','guides','formats','comms_lock','activity','newcup','cups','evarchive','admin8','exempt','mark','guests','desk','lookup','refresh','journal.export']),
    'профиль': ('Личное дело', ['me','log','daily','table.bp.0','shop','calc','archive']),
    'контракты': ('Контракты', ['daily','log']),
    'терминал': ('CORE', ['ai']),
    'Музыка': ('Музыка', ['pause','silence']),
    'отпуск': ('Отпуск', ['leave','back']),
    'очередь': ('Очередь поддержки', ['support.queue','support.archive','support.stats.7']),
}
MAX_BYTES=256*1024
MAX_SIDE=350
# Keep the identifiers used by runtime._board_kind to recover panels after restart.
REQUIRED = {
    'управление':['alarm','refresh'], 'профиль':['me','log'],
    'контракты':['daily','log'], 'терминал':['ai'], 'Музыка':['pause','silence'],
    'отпуск':['leave','back'], 'очередь':['support.queue','support.archive'],
}


def load_media(value):
    """Strictly limit both compressed and decompressed work; never fetch URLs."""
    if not isinstance(value,str) or len(value)>4*((MAX_BYTES+2)//3):
        raise ValueError('Файл должен быть не больше 256 КБ.')
    try:
        raw=base64.b64decode(value,validate=True)
        if not raw or len(raw)>MAX_BYTES:raise ValueError()
        with Image.open(io.BytesIO(raw),formats=('PNG','GIF')) as im:
            if max(im.size)>MAX_SIDE or min(im.size)<1 or im.n_frames>24:
                raise ValueError()
            frames=[]
            for i in range(im.n_frames):
                im.seek(i)
                picture=ImageOps.contain(im.convert('RGBA'),(350,350),Image.Resampling.LANCZOS)
                bg=Image.new('RGB',(350,350),'#151412')
                bg.paste(picture,((350-picture.width)//2,(350-picture.height)//2),picture)
                frames.append(bg)
            return frames
    except (OSError,ValueError,binascii.Error,Image.DecompressionBombError,EOFError) as exc:
        raise ValueError('Допустим PNG/GIF до 350×350, до 24 кадров, до 256 КБ.') from exc


def validate(value, key, previous):
    access.check(isinstance(value,dict))
    title=access.field(value,'title',60)
    description=access.field(value,'description',160)
    color=access.field(value,'color',7)
    motion=value.get('motion','inherit')
    access.check(not color or re.fullmatch(r'#[0-9a-fA-F]{6}',color),'Неверный цвет.')
    access.check(motion in ('inherit','gif','text'))
    labels=value.get('labels',{});order=value.get('order',[])
    allowed=PANELS[key][1]
    hidden=value.get('hidden',[])
    access.check(isinstance(hidden,list) and len(hidden)<=len(allowed)
                 and all(isinstance(k,str) and k in allowed and k not in REQUIRED[key] for k in hidden)
                 and len(set(hidden))==len(hidden),'Нельзя скрыть обязательное или неизвестное действие.')
    headings=value.get('headings',{})
    access.check(isinstance(headings,dict) and set(headings)<=({'clan','events','help'} if key=='управление' else set())
                 and all(isinstance(v,str) and len(v)<=60 for v in headings.values()),'Проверьте названия списков.')
    access.check(isinstance(labels,dict) and set(labels)<=set(allowed) and all(isinstance(v,str) and len(v.strip())<=60 for v in labels.values()),'Недопустимая подпись кнопки.')
    access.check(isinstance(order,list) and len(order)<=len(allowed) and all(isinstance(v,str) and v in allowed for v in order) and len(set(order))==len(order),'Недопустимый порядок кнопок.')
    media=previous.get('media','')
    if value.get('clear_media') is True:media=''
    if 'media' in value:
        try:load_media(value['media'])
        except ValueError as exc:raise web.HTTPBadRequest(text=str(exc)) from None
        media=value['media']
    return dict(title=title,description=description,color=color,motion=motion,labels={k:v.strip() for k,v in labels.items() if v.strip()},order=order,media=media,
                hidden=hidden,headings={k:v.strip() for k,v in headings.items() if v.strip()})


def effective(s,key,pro):
    if not pro or key not in PANELS:return {}
    return s.get('panel_studio',{}).get(key,{})


def apply_style(card,buttons,style):
    if not style:return card,buttons
    model,head,lines,*rest=card
    card=(model,style.get('title') or head,[*lines,*textwrap.wrap(style.get('description',''),45)],*rest)
    labels=style.get('labels',{});order=style.get('order',[])
    updated=[(k+'|'+(labels.get(k) or label),k) for k,label in (v.split('|',1) for v in buttons)
             if k not in style.get('hidden',())]
    return card,[v for v,k in sorted(updated,key=lambda pair:order.index(pair[1]) if pair[1] in order else len(order))]


async def handle(b,g,uid,data):
    if not admin(b,g,uid) or access.plan(g.id)['name']!='Pro':
        raise web.HTTPForbidden(text='Расширенный редактор доступен владельцу и тех. администратору BUNKER Pro.')
    s=b.s;op=data.get('op','read')
    values=s.get('panel_studio',{});history=s.get('panel_studio_previous',{})
    if op!='read':
        if data.get('rev')!=s.get('rev8',0) or b.busy or b.lock.locked() or 'rebuild' in s:
            raise web.HTTPConflict()
        access.check(s.get('guild')==g.id,'Сначала завершите /setup.')
        key=data.get('key');access.check(isinstance(key,str) and key in PANELS)
        values=dict(values);history=dict(history)
        old=values.get(key,{})
        if op=='save':
            import asyncio
            # Image decompression is bounded and moved off the Discord event loop.
            new=await asyncio.to_thread(validate,data.get('value'),key,old)
            if data.get('rev')!=s.get('rev8',0) or b.busy or b.lock.locked() or 'rebuild' in s or not access.allowed(g.id) or not admin(b,g,uid) or access.plan(g.id)['name']!='Pro':
                raise web.HTTPConflict()
            values[key]=new
        elif op=='reset':values.pop(key,None)
        elif op=='undo':
            access.check(key in history,'Нет предыдущего оформления.')
            if history[key]:values[key]=history[key]
            else:values.pop(key,None)
        else:raise web.HTTPBadRequest()
        history[key]=old
        config.commit(b,g,uid,dict(panel_studio=values,panel_studio_previous=history),'Оформление Discord · '+key)
    defaults={key:dict(item.split('|',1) for item in b.PANEL_ACTIONS[key]) for key in PANELS}
    channels={}
    for key in PANELS:
        channel=b.chan(g,key)
        channels[key]=dict(name=channel.name if channel else '',enabled=b.panel_enabled(key))
    return dict(rev=s.get('rev8',0),panels=PANELS,required=REQUIRED,defaults=defaults,channels=channels,
                groups={k:[label,sorted(items)] for k,(label,items) in b.HQ_GROUPS.items()},
                unavailable=[k for k in PANELS['управление'][1] if not b.hq_available(k)],
                settings={k:{**{a:v for a,v in p.items() if a!='media'},'has_media':bool(p.get('media'))} for k,p in values.items() if k in PANELS},undo=list(history))
