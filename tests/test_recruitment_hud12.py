"""Web/Discord recruitment validation and history, using a local database."""
import asyncio
import contextlib
import tempfile
import time
from types import SimpleNamespace as N
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import web

import bunker_access as access
import bunker_recruitment as recruit


async def rejects(call, phrase):
    try:
        await call()
    except web.HTTPBadRequest as exc:
        assert phrase in exc.text, exc.text
        return
    raise AssertionError("Invalid submission accepted")


async def run():
    gid = "123456789012345678"
    owner = "123456789012345679"
    uid = "123456789012345680"
    other = "123456789012345681"
    with (tempfile.TemporaryDirectory() as td, contextlib.chdir(td),
          patch.object(access, "DB", None), patch.object(access, "allowed", return_value=True),
          patch.object(access.bunker_roles, "manages", return_value=True)):
        state = dict(guild=int(gid), clan=dict(age=18, hours=1000),
                     plus=dict(minimum=True, blockvac=False, cooldown=24),
                     cases={}, web_questions=[
                         dict(title="Опыт рейдов", kind="number", required=True),
                         dict(title="Ссылка на клип", kind="url", required=False),
                         dict(title="О себе", kind="long", required=True)])
        guild = N(id=int(gid), owner_id=int(owner), unavailable=False, get_member=lambda _: None)
        ops = N(checklist=Mock(), islink=lambda v:v.startswith("7656"),
                steam=AsyncMock(return_value=dict(id="76561198000000000", hours=1250, vac=0, game=0)))
        b = N(s=state, bunker=ops, answers76=N(cases=asyncio.Lock()), db=N(online=set()))
        host = N(apps={int(gid): b}, get_guild=lambda i:guild if i==int(gid) else None)
        access.set_recruitment(gid, "Test", True)
        access.db().execute("UPDATE clan_profiles SET is_public=1 WHERE gid=?", (gid,))
        schema = recruit.form(host, gid, uid)
        data = dict(revision=schema["revision"], nick="Рейдер", age=19,
                    steam_or_hours="1400", answers=["5", "", "Строитель"])
        send = lambda **changes: recruit.submit(host, gid, uid, "Candidate", dict(data, **changes))
        await rejects(lambda:send(age=17), "Минимальный возраст")
        await rejects(lambda:send(age="19"), "возраст")
        await rejects(lambda:send(steam_or_hours="999"), "1000")
        await rejects(lambda:send(answers=["пять","","текст"]), "Введите число")
        await rejects(lambda:send(answers=["5","javascript:bad","текст"]), "Нужна ссылка")
        await rejects(lambda:send(answers=["5",""," "]), "Заполните поле")
        await rejects(lambda:send(revision="old"), "Анкета изменилась")
        # A concurrent submission cannot create a duplicate record.
        first, second = await asyncio.gather(send(), send(), return_exceptions=True)
        receipt = next(v for v in (first,second) if isinstance(v,dict))
        assert any(isinstance(v,web.HTTPBadRequest) for v in (first,second))
        active = access.clan_applications_list(gid,owner,host,False)
        assert len(active)==1 and "Опыт рейдов · 5" in active[0]["message"]
        assert not access.clan_applications_list(gid,owner,host,True)
        assert recruit.status(state,gid,uid)["pending"]
        access.clan_ticket_decide(receipt["id"],owner,"rejected","Не подходит",host)
        assert not access.clan_applications_list(gid,owner,host,False)
        archived=access.clan_applications_list(gid,owner,host,True)
        assert archived[0]["reason"]=="Не подходит"
        assert recruit.form(host,gid,uid)["cooldown_until"]>time.time()
        await rejects(lambda:send(),"Повторная заявка")
        access.db().execute("UPDATE clan_applications SET updated=updated-86401 WHERE id=?",(receipt["id"],))
        assert recruit.status(state,gid,uid)==dict(pending=False,cooldown_until=0)
        state["cases"]["discord"] = dict(type="apply",u=uid,closed=False,signal="На рассмотрении")
        await rejects(lambda:send(),"открытая заявка")
        state["cases"]["discord"].update(closed=True,signal="Закрыто",finished=int(time.time()))
        await rejects(lambda:send(),"Повторная заявка")
        state["cases"]["discord"]["signal"]="Принят в клан"
        state["plus"]["blockvac"]=True
        schema=recruit.form(host,gid,other)
        data.update(revision=schema["revision"])
        await rejects(lambda:send(),"профиль Steam")
        ops.steam.return_value=dict(id="76561198000000000",hours=1250,vac=1,game=0)
        await rejects(lambda:send(steam_or_hours="76561198000000000"),"без VAC")
        ops.steam.return_value=dict(id="76561198000000000",hours=1250,vac=0,game=0)
        verified=await send(steam_or_hours="76561198000000000")
        assert "1250 ч Rust" in access.clan_ticket_info(verified["id"])["message"]
        assert "владение не подтверждено" in access.clan_ticket_info(verified["id"])["message"]
        access.db().close()
    print("OK · structured validation, shared cooldown, archive, concurrency and Steam")


if __name__ == "__main__":
    asyncio.run(run())
