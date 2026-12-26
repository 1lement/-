from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch
import time
import discord as d
from PIL import Image
from ..core import mail


async def test():
    members = {n: N(id=n, bot=False, roles=[N(id=n)], display_name="Игрок",
                    send=AsyncMock()) for n in (1, 2, 3)}
    members[1].send.side_effect = d.Forbidden(N(status=403, reason="DM"), "closed")
    g = N(id=10, name="Клан", get_member=members.get)
    c = N(id=20, permissions_for=lambda m: N(view_channel=True))
    e = dict(mail=None, mid=30, channel=20, closed=False, cancel=False,
             invited=["1","2","2","3"], type="Сбор", reason="Тренировка",
             start=int(time.time())+600, end=int(time.time())+1200, must=False)
    b = N(s=dict(events={"9":e},roles={"Основа":1,"Рекрут":2,"Гость":3}),
          chan=lambda *_: c, db=N(save=Mock()), log=AsyncMock())
    with patch.object(mail.asyncio, "sleep", AsyncMock()):
        mail.enqueue(b, g, "9", e)
        mail.enqueue(b, g, "9", e)
        await mail.jobs["9"]
        mail.enqueue(b, g, "9", e)
    assert e["mail"] == {"1":"blocked","2":"sent"} and not mail.jobs
    members[3].send.assert_not_called()
    user = members[2]
    user.send.assert_awaited_once()
    assert user.send.await_args.kwargs["view"].children[0].url.endswith("/10/20/30")
    await mail.greeting(g,user,False,"Устав",None,False)
    await mail.greeting(g,user,True,"Уровень 7",None,False)
    await mail.level(g,user,(7,"",["Игрок","6 → 7"],7))
    pics = [call.kwargs["file"].fp for call in user.send.await_args_list]
    assert len({p.getvalue() for p in pics}) == 4
    assert all(Image.open(p).n_frames > 1 for p in pics)
    print("OK · ЛС и GIF, закрытый профиль, Трайал, исключение гостей, повтор рассылки")
