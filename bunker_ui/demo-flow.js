// Demonstration only. The demo never sends requests to a Discord guild.
function demoFlow(){
 const data={
 "config": {
  "clan": {
   "name": "Redoubt",
   "tag": "RUST",
   "age": 16,
   "hours": 1000,
   "note": "Микрофон",
   "recruiting": true,
   "title": "ВСТУПИТЬ В КЛАН",
   "text": "",
   "closed_title": "НАБОР ЗАКРЫТ",
   "closed_text": "Набор временно закрыт.",
   "apply_label": "Подать заявку"
  },
  "voice": [
   3,
   8,
   2
  ],
  "logmode": "normal",
  "moderation": {
   "filter": false,
   "ladder": false,
   "words": []
  },
  "rights": {
   "warn": 1,
   "mute": 1,
   "unmute": 1,
   "voicemute": 1,
   "voicefree": 1,
   "deaf": 1,
   "hear": 1,
   "kick": 2,
   "tempban": 3,
   "ban": 4,
   "unban": 4,
   "note": 1,
   "trial": 1,
   "afk": 1,
   "disconnect": 1,
   "nickname": 1,
   "role": 4,
   "remove": 4,
   "bp": 3,
   "scrap": 3,
   "xp": 3,
   "clear": 1
  },
  "support": {
   "raid": false,
   "times": [
    15,
    30,
    60,
    1440
   ],
   "templates": [
    "Обращение принято в работу.",
    "Мы занимаемся решением проблемы.",
    "Предоставьте дополнительные доказательства.",
    "Уточните дату и время произошедшего.",
    "Пришлите ссылку на видеозапись или скриншот.",
    "Обращение передано Лидеру.",
    "Нарушение подтверждено. Приняты меры.",
    "Недостаточно доказательств.",
    "Проблема устранена.",
    "Предложение принято на рассмотрение."
   ]
  },
  "guard": {
   "window": 5,
   "burst": 6,
   "duplicates": 3,
   "mentions": 4,
   "caps": 0,
   "invites": true,
   "strikes": 3,
   "timeout": 10
  },
  "xp": {
   "message": 3,
   "cooldown": 60,
   "daily": 50,
   "voice": 20
  },
  "rooms": {
   "name": "Комната {user}",
   "limit": 0,
   "bitrate": 64,
   "locked": false,
   "video": true
  },
  "greetings": {
   "channel": "",
   "dm": true,
   "picture": true,
   "links": true,
   "delay": 0,
   "delete": 0
  },
  "logging": {
   "discipline": true,
   "security": true,
   "join": true,
   "leave": true,
   "members": true,
   "voice": true,
   "edit": true,
   "delete": true,
   "roles": true,
   "mod": true,
   "structure": true,
   "rooms": true,
   "money": true,
   "cup": true,
   "actions": true
  },
  "rates": {
   "Старт вайпа": [
    15,
    5,
    20,
    100,
    25,
    40,
    250
   ],
   "Антирейд": [
    10,
    5,
    15,
    80,
    20,
    30,
    150
   ],
   "Рейд": [
    10,
    5,
    10,
    50,
    15,
    25,
    150
   ],
   "Сбор": [
    5,
    3,
    5,
    30,
    10,
    15,
    75
   ],
   "Тренировка": [
    5,
    2,
    0,
    25,
    0,
    0,
    75
   ],
   "Собрание": [
    5,
    3,
    5,
    20,
    10,
    15,
    75
   ],
   "Дополнительно": [
    3,
    1,
    0,
    15,
    0,
    0,
    75
   ]
  },
  "plus": {
   "question": "О себе",
   "specialty": "Специализация",
   "cooldown": 0,
   "trial": 7,
   "minimum": false,
   "blockvac": false,
   "alarm": 120,
   "repeat": 0,
   "wipe": 0,
   "servers": "",
   "reset": true,
   "bonus": 100,
   "welcome": "Добро пожаловать на {server}, {user}! Нас уже {memberCount}. Загляни в устав и заполни анкету.",
   "farewell": "",
   "color": "#ff773f",
   "title": "БУНКЕР",
   "rules": "",
   "gif": true
  },
  "modules": {
   "heal9": true,
   "voice": true,
   "music": false,
   "core": false,
   "cups": true,
   "events": true,
   "tickets": true,
   "guests": true,
   "welcome": true
  },
  "roles": {
   "Лидер": "",
   "Тех. администратор": "",
   "Офицер": "",
   "Рейд-лидер": "",
   "Основа": "",
   "Рекрут": "",
   "Комбатер": "",
   "Билдер": "",
   "Электрик / Трубач": "",
   "Сортировщик": "",
   "Фермер / Крафтер": "",
   "Пилот": "",
   "Гость": ""
  },
  "cats": {
   "КПП": "",
   "УВЕДОМЛЕНИЯ": "",
   "ПОДДЕРЖКА": "",
   "ПРОГРЕСС": "",
   "БУНКЕР": "",
   "ПРИВАТЫ": "",
   "ШТАБ": "",
   "ТИКЕТЫ": "",
   "СОБЕСЕДОВАНИЯ": "",
   "ЛОГИ И АУДИТ": "",
   "ОСНОВНОЙ СОСТАВ": "",
   "НЕЙРОСЕТЬ": "",
   "ГОСТЕВАЯ ЗОНА": ""
  },
  "channels": {
   "вступить-в-клан": "",
   "устав": "",
   "справочник": "",
   "сборы": "",
   "мейн": "",
   "турниры": "",
   "тикеты": "",
   "профиль": "",
   "рейтинг": "",
   "консоль": "",
   "общение": "",
   "медиа": "",
   "отпуск": "",
   "контракты": "",
   "База": "",
   "Рейд": "",
   "Музыка": "",
   "Создать": "",
   "АФК": "",
   "управление": "",
   "модерация": "",
   "аналитика": "",
   "обновления": "",
   "очередь": "",
   "логи": "",
   "безопасность": "",
   "основной-чат": "",
   "сдача-фарма": "",
   "сейф-кодов": "",
   "терминал": "",
   "гостевое-общение": "",
   "Гостевой вход": ""
  },
  "questions": [
   {
    "title": "Специализация",
    "kind": "text",
    "required": true
   },
   {
    "title": "О себе",
    "kind": "text",
    "required": true
   }
  ]
 },
 "choices": {
  "roles": {
   "Лидер": "roles",
   "Тех. администратор": "roles",
   "Офицер": "roles",
   "Рейд-лидер": "roles",
   "Основа": "roles",
   "Рекрут": "roles",
   "Комбатер": "roles",
   "Билдер": "roles",
   "Электрик / Трубач": "roles",
   "Сортировщик": "roles",
   "Фермер / Крафтер": "roles",
   "Пилот": "roles",
   "Гость": "roles"
  },
  "cats": {
   "КПП": "category",
   "УВЕДОМЛЕНИЯ": "category",
   "ПОДДЕРЖКА": "category",
   "ПРОГРЕСС": "category",
   "БУНКЕР": "category",
   "ПРИВАТЫ": "category",
   "ШТАБ": "category",
   "ТИКЕТЫ": "category",
   "СОБЕСЕДОВАНИЯ": "category",
   "ЛОГИ И АУДИТ": "category",
   "ОСНОВНОЙ СОСТАВ": "category",
   "НЕЙРОСЕТЬ": "category",
   "ГОСТЕВАЯ ЗОНА": "category"
  },
  "channels": {
   "вступить-в-клан": "text",
   "устав": "text",
   "справочник": "forum",
   "сборы": "text",
   "мейн": "text",
   "турниры": "text",
   "тикеты": "text",
   "профиль": "text",
   "рейтинг": "text",
   "консоль": "text",
   "общение": "text",
   "медиа": "text",
   "отпуск": "text",
   "контракты": "text",
   "База": "voice",
   "Рейд": "voice",
   "Музыка": "voice",
   "Создать": "voice",
   "АФК": "voice",
   "управление": "text",
   "модерация": "text",
   "аналитика": "text",
   "обновления": "text",
   "очередь": "text",
   "логи": "text",
   "безопасность": "text",
   "основной-чат": "text",
   "сдача-фарма": "text",
   "сейф-кодов": "text",
   "терминал": "text",
   "гостевое-общение": "text",
   "Гостевой вход": "voice"
  }
 },
 "pools": {
  "roles": []
 },
 "limits": {
  "warn": 1,
  "mute": 1,
  "unmute": 1,
  "voicemute": 1,
  "voicefree": 1,
  "deaf": 1,
  "hear": 1,
  "kick": 2,
  "tempban": 3,
  "ban": 4,
  "unban": 4,
  "note": 1,
  "trial": 1,
  "afk": 1,
  "disconnect": 1,
  "nickname": 1,
  "role": 4,
  "remove": 4,
  "bp": 3,
  "scrap": 3,
  "xp": 3,
  "clear": 1
 },
 "labels": {
  "warn": "Предупреждение",
  "mute": "Мут",
  "unmute": "Снять мут",
  "voicemute": "Голосовой мут",
  "voicefree": "Снять войс-мут",
  "deaf": "Отключить звук",
  "hear": "Вернуть звук",
  "kick": "Кик",
  "tempban": "Временный бан",
  "ban": "Бан",
  "unban": "Разбан",
  "note": "Заметка штаба",
  "trial": "Испытательный срок",
  "afk": "Перенести в АФК",
  "disconnect": "Отключить",
  "nickname": "Никнейм",
  "role": "Выдать роль",
  "remove": "Снять роль",
  "bp": "BP",
  "scrap": "Скрап",
  "xp": "XP"
 },
 "bitrate": 96,
 "blocked": [],
 "community": true,
 "administrator": true,
 "modules": [
  [
   "heal9",
   "Восстановление структуры",
   true
  ],
  [
   "voice",
   "Приватные комнаты",
   true
  ],
  [
   "music",
   "Музыка",
   true
  ],
  [
   "core",
   "ИИ CORE",
   true
  ],
  [
   "cups",
   "Турниры",
   true
  ],
  [
   "events",
   "Новые сборы",
   true
  ],
  [
   "tickets",
   "Новые обращения",
   true
  ],
  [
   "guests",
   "Гостевой вход",
   true
  ],
  [
   "welcome",
   "Приветствия",
   true
  ]
 ]
}
 data.gid='demo';data.guild='Redoubt';data.members=48;data.rev=1;data.demo=true
 Object.assign(data.config.xp,{level:25,five:100,fifteen:300})
 data.config.squad={rocket:2,cover:5,build:2,loot:2}
 data.config.exceptions={roles:[],text:[],domains:[]}
 let serial=100
 for(const [section,entries] of Object.entries(data.choices)){
   for(const [name,type] of Object.entries(entries)){
     const id=String(++serial)
     data.config[section][name]=id
     ;(data.pools[type]??=[]).push([id,name])
   }
 }
 for(const type of Object.keys(data.pools))data.pools[type].push([String(++serial),'Резерв'])
 data.pools.roles.push([String(++serial),'Комбат 2'],[String(++serial),'Комбат 3'])
 data.pools.recognition=data.pools.roles
 data.config.bindings=Object.fromEntries(Object.entries(data.config.roles).map(([k,id])=>[k,{primary:id,extra:[]}]))
 data.config.matrix={}
 data.actions={alarm:2,formats:2,create:2,newcup:2,activity:2,review:2,play:1,ai:1,settings:3}
 const labels={"hq": "Штаб", "updates": "Обновления бота", "clan": "Клан и набор", "events": "Сборы и уведомления", "tickets": "Поддержка", "progress": "Профиль, рейтинг и контракты", "social": "Общение и голосовые каналы", "voice": "Приватные комнаты", "moderation": "Модерация и управление", "security": "Сейф и аудит", "welcome": "Приветствия", "core": "ИИ CORE (Pro)", "music": "Музыка (Pro)", "cups": "Турниры (Pro)", "automation": "Автоматизации (Pro)", "guests": "Гостевая зона"}
 data.plan='Pro'
 data.wizard={labels,available:Object.keys(labels),selected:Object.keys(labels).filter(k=>k!=='updates'&&data.config.modules[k]!==false),tech:true}
 let proposal
 function state(){
   data.modules=data.modules.map(([k,t])=>[k,t,data.config.modules[k]])
   return structuredClone(data)
 }
 return async(action,body)=>{
   if(action==='me')return {}
   if(action==='state')return state()
   if(action==='installation'){
     if(body.op==='preview'){
       if(body.kind!=='install')throw Error('В демо доступна только имитация установки.')
       proposal=body.selected
       return {token:'demo',lines:['Демо • Discord не изменится',...proposal.map(k=>labels[k])]}
     }
     if(!proposal||body.token!=='demo')throw Error('Повторите предпросмотр')
     data.wizard.selected=proposal
     for(const k of Object.keys(data.config.modules))if(labels[k])data.config.modules[k]=proposal.includes(k)
     proposal=null
     data.rev++
     data.wizard.report='Шаблон применён в демо'
     return {report:data.wizard.report}
   }
   if(action==='save'){
     for(const [k,v] of Object.entries(body.sections)){
       if(['roles','channels','cats','bindings'].includes(k))Object.assign(data.config[k],v)
       else data.config[k]=structuredClone(v)
     }
     data.rev++;return state()
   }
   throw Error('В демо доступны только локальные настройки.')
 }
}
