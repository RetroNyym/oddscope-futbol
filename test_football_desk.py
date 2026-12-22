"""Offline regression tests for the bulletin, research views and settlement."""
import json
import time
import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

import db
import forecasts
import macnet
import odds_journal
import research
import research_ui
from football_app import App


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class FootballDeskTest(unittest.TestCase):
    def setUp(self):
        self.path=patch.object(db,"DB_PATH",":memory:")
        self.path.start()
        self.addCleanup(self.path.stop)
        self.con=db.init_db()
        def close():
            self.con.close()
            del db._local.conn
        self.addCleanup(close)
        self.now=time.time()
        self.row=dict(ts=self.now+600,home="Ev",away="Dep",league="Lig",state="0",hs=None,vs=None,code="12",half="",
                      odds={"Maç Sonucu":{"1":[2,1.8],"X":[3,3.2],"2":[4,4.1]},"Karşılıklı Gol":{"Var":[1.4,1.6]}})
        self.snap=dict(rows={"a":self.row},received=self.now,counts={macnet.day_of(self.row["ts"]):1})
        for mode in ("scores","board"):
            db.set_meta("macnet_"+mode,json.dumps(self.snap))
        self.app=App()
        self.addCleanup(self.app.destroy)

    def test_bulletin_and_filters(self):
        desk=self.app.tab_bulletin
        desk.quick("Tümü")
        self.assertEqual(list(desk.shown),["a"])
        desk.rules=[["Maç Sonucu","1",1.7,1.9],["Karşılıklı Gol","Var",1.6,1.6]]
        desk.render()
        self.assertEqual(list(desk.shown),["a"])
        desk.rules[1][2]=1.7
        desk.render();self.assertFalse(desk.shown)
        desk.reset();desk.quick("Tümü")
        desk.sort_by("1");desk.toggle_watch()
        self.assertIn("a",desk.watch)
        desk.quick("Canlı")
        self.assertFalse(desk.shown)
        desk.snap["scores"]["rows"]["a"]["state"]="1"
        desk.render()
        self.assertIn("a",desk.shown)
        desk.quick("Tümü");self.assertEqual(desk.shown["a"]["state"],"1")
        desk.low.set("1.7");desk.high.set("1.9")
        research_ui.filter_tools(desk)
        win=next(w for w in desk.winfo_children() if isinstance(w,tk.Toplevel))
        buttons={b.cget("text"):b for b in descendants(win) if isinstance(b,ttk.Button)}
        buttons["Bültendeki koşulu ekle"].invoke()
        with patch("tkinter.simpledialog.askstring",return_value="Ev oranı"):
            buttons["İsimle kaydet"].invoke()
        self.assertIn("Maç Sonucu",json.loads(research.connection().execute("SELECT rules FROM presets").fetchone()[0])[0])
        buttons["Bugünkü eşleşmelerim"].invoke()
        buttons["Koşulları bültene uygula"].invoke()
        self.assertEqual(len(desk.rules),1)

    def test_history_and_archive(self):
        research.observe({"a":self.row},self.now,True)
        research.observe({"a":self.row},self.now+2,True)
        self.assertEqual(self.con.execute("SELECT count(*) FROM price_moves").fetchone()[0],4)
        past=dict(ts=self.now-86400,h="Ev",a="Dep",lg="Lig",fh=2,fa=1,odds={"1":[1.85]})
        research.import_archive({"old":past,"future":dict(past,ts=self.now+86400)},self.now)
        similar,home,away=research.evidence(self.row,"1",.05,5)
        self.assertEqual((len(similar),len(home),len(away)),(1,1,1))
        desk=self.app.tab_bulletin;desk.quick("Tümü")
        desk.analyze_match()
        win=next(w for w in desk.winfo_children() if isinstance(w,tk.Toplevel))
        book=next(w for w in descendants(win) if isinstance(w,ttk.Notebook))
        self.assertEqual(len(book.tabs()),6)
        self.assertIn("Club geçmişi",[book.tab(t,"text") for t in book.tabs()])
        next(b for b in descendants(win) if isinstance(b,ttk.Button) and "kaydet" in b.cget("text")).invoke()
        self.assertEqual(self.con.execute("SELECT event FROM odds_notes").fetchone()[0],"a")
        research.observe({"a":dict(self.row,state="4",hs=2,vs=1)},self.now+10,False)
        for m,s,expected in (("Maç Sonucu","1","İsabetli"),("Karşılıklı Gol","Yok","İsabetsiz"),("Altı/Üstü 2,5","Üst","İsabetli"),("Diğer","1","Değerlendirme dışı")):
            self.assertEqual(research.status(m,s,"4",2,1),expected)
        self.assertEqual(research.status("Maç Sonucu","1","6",None,None),"İade")
        odds_journal.history(self.app)
        labels=[str(w.cget("text")) for w in descendants(self.app) if isinstance(w,ttk.Label)]
        self.assertTrue(any("1/1 isabet" in s for s in labels))

    def test_replay_alerts_and_coverage(self):
        past=dict(ts=self.now-86400,h="Ev",a="Dep",lg="Lig",fh=2,fa=1,odds={"1":[1.85],"kgv":[1.65]})
        research.import_archive({"old":past},self.now)
        rules=[["Maç Sonucu","1",1.8,1.9],["Karşılıklı Gol","Var",1.6,1.7]]
        rows=research.replay(rules,("Altı/Üstü 2,5","Üst"),0,self.now)
        self.assertEqual([state for _,state in rows],["İsabetli"])
        with self.assertRaises(ValueError):research.replay([["Yabancı","1",1,2]],("Maç Sonucu","1"),0,self.now)
        con=research.connection()
        with con:con.execute("INSERT INTO alerts VALUES(?,?,?,?,?,?,?,NULL,NULL)",("a","Maç Sonucu","1","≤",1.9,"Ev – Dep",self.now))
        research.observe({"a":self.row},self.now-1,True)
        self.assertIsNone(con.execute("SELECT fired FROM alerts").fetchone()[0])
        research.observe({"a":self.row},self.now+1,True)
        research.observe({"a":self.row},self.now+2,True)
        self.assertEqual(con.execute("SELECT fired,price FROM alerts").fetchone()[:],(self.now+1,1.8))
        research_ui.alerts_window(self.app)
        research_ui.coverage(self.app.tab_bulletin)
        from io import StringIO
        from widgets import export_rows
        class Buffer(StringIO):
            def __exit__(self,*args):pass
        buf=Buffer()
        self.app.tab_bulletin.quick("Tümü")
        with patch("builtins.open",return_value=buf):
            export_rows(self.app.tab_bulletin.table,"test.csv")
        self.assertIn("Ev;–;Dep",buf.getvalue())

    def test_daily_and_toto_coupons_are_frozen(self):
        import coupons
        from datetime import datetime
        now=datetime(2026,12,10,9,tzinfo=forecasts.TR).timestamp()
        rows={}
        for i in range(5):
            event=str(i);ts=now+3600+i
            rows[event]=dict(self.row,ts=ts,observed=now)
            self.con.execute("""INSERT INTO daily_forecasts(product,event,kickoff,saved,home,away,pick,probability,model,explanation)
                VALUES('İddaa',?,?,?,?,?,'1',?,'test','test')""",("mac:"+event,ts,now-10,"Ev"+event,"Dep",.8-i*.03))
        for i in range(15):
            self.con.execute("""INSERT INTO daily_forecasts(product,event,kickoff,saved,home,away,pick,probability,model,explanation,cycle)
                VALUES('Spor Toto',?,?,?,?,?,'1',.5,'test','test','test')""",(f"test/{i:02}",now+7200+i,now-10,"Ev","Dep"))
        db.set_meta("macnet_board",json.dumps(dict(rows=rows,received=now)))
        coupons.build(now)
        tickets=coupons.tickets()
        self.assertEqual(sorted(len(r["legs"]) for r in tickets),[2,3,15])
        self.con.execute("UPDATE daily_forecasts SET probability=0.3")
        coupons.build(now+1)
        self.assertEqual(tickets,coupons.tickets())
        self.con.execute("UPDATE daily_forecasts SET result='1' WHERE product='İddaa'")
        self.con.execute("UPDATE daily_forecasts SET result='X' WHERE event='mac:0'")
        self.assertEqual(sorted(r["status"] for r in coupons.tickets()),["Bekliyor","Tutmadı","Tuttu"])
        self.app.open("won")
        self.assertEqual(len(self.app.coupon_desk.rows),1)
        self.assertEqual(len(self.app.coupon_desk.legs.get_children()),3)

    def test_individual_winners(self):
        import coupons
        import winners
        kickoff=self.now-9000
        game=dict(self.row,ts=kickoff,state="4",hs=1,vs=2,half="1-0",home="Cerezo Osaka")
        research.observe({"osaka":game},self.now,False)
        leg=dict(event="mac:osaka",home=game["home"],away="Dep",pick="1/2",market=winners.HALF,
                 probability=10/120,price=24,kickoff=kickoff,model="Test")
        other=dict(leg,event="mac:waiting",pick="2/1")
        con=coupons.connection()
        con.execute("INSERT INTO coupons VALUES(?,?,?,?,?,?)",
                    ("old/risk/ek/test","2026-01-01","Dönüş","İddaa",kickoff-45,json.dumps([leg,other])))
        self.app.open("won")
        panel=self.app.coupon_desk.all_hits
        self.assertEqual([r["pick"] for r in panel.rows],["1/2"])
        self.assertEqual(panel.rows[0]["score"],"1-0 / 1-2")
        self.assertEqual(panel.rows[0]["price"],24)
        self.assertEqual(coupons.tickets()[0]["status"],"Bekliyor")
        research.observe({"waiting":game},self.now,False)
        winners.save_candidates([("osaka",kickoff,winners.HALF,"1/2",24,.08),
                                 ("osaka",kickoff,winners.SCORE,"1:2",9,.12)],kickoff-30)
        winners.save_candidates([("waiting",kickoff,winners.SCORE,"1:2",9,.12)],kickoff+1)
        self.app.coupon_desk.render()
        self.assertEqual(coupons.tickets()[0]["status"],"Tutmadı")
        self.assertEqual(len(panel.rows),2)
        self.assertEqual(len(next(r for r in panel.rows if r["pick"]=="1/2")["sources"]),2)
        panel.buttons["Çok yüksek risk"].invoke()
        self.assertEqual([r["pick"] for r in panel.rows],["1/2"])
        self.app.coupon_desk.render()
        self.assertEqual(len(panel.rows),1)
        panel.buttons["Yüksek risk"].invoke()
        self.assertEqual([r["pick"] for r in panel.rows],["1:2"])
        panel.buttons["Standart"].invoke()
        self.assertFalse(panel.table.get_children())
        panel.buttons["Tümü"].invoke()
        self.assertEqual(len(panel.rows),2)
        self.app.coupon_desk.show_tickets()
        self.app.open("coupons")
        self.assertFalse(self.app.coupon_desk.all_hits.winfo_manager())

    def test_score_and_halftime_probabilities(self):
        import score_model
        vec=forecasts.vector({"1":1.8,"X":3.2,"2":4.1})
        historical=[(self.now-86400,vec,2,1,(1,0))]*40+[(self.now-86400,vec,0,0,(0,0))]*40
        historical.extend([(self.now+86400,vec,9,9,(5,5))]*60)
        row=dict(self.row,observed=self.now,odds=dict(self.row["odds"],**{"Maç Skoru":{"2:1":[7,8]},"İlk Yarı/Maç Sonucu":{"0/0":[4,5]}}))
        with patch.object(score_model,"examples",return_value=historical):
            result=score_model.for_event("x",row)
            for group in result.values():
                self.assertAlmostEqual(sum(r[1] for r in group),1)
                self.assertEqual(group[0][4],80)
            self.assertEqual(dict((r[0],r[2]) for r in result["Maç Skoru"])["2:1"],8)
            self.assertEqual(dict((r[0],r[2]) for r in result["İlk Yarı/Maç Sonucu"])["X/X"],5)
            self.assertEqual(len(result["İlk Yarı/Maç Sonucu"]),9)
            self.assertEqual(score_model.predict(dict(row,state="1")),{})
            self.assertEqual(score_model.for_event("x",dict(row,state="1")),json.loads(json.dumps(result)))

    def test_risk_tickets_and_optional_follow(self):
        import coupons
        from datetime import datetime
        now=datetime(2026,12,11,9,tzinfo=forecasts.TR).timestamp()
        games={}
        for key in ("a","b"):
            games[key]=dict(self.row,ts=now+3600,observed=now,odds={"Maç Skoru":{},"İlk Yarı/Maç Sonucu":{}})
        db.set_meta("macnet_board",json.dumps(dict(rows=games,received=now)))
        options={"Maç Skoru":[("0:0",.4,2.9,48,120),("2:1",.2,6,24,120)],
                 "İlk Yarı/Maç Sonucu":[("X/1",.3,4,36,120)]}
        with patch("score_model.predict",return_value=options):
            coupons.build(now)
            coupons.build(now+30)
        slips=coupons.tickets()
        self.assertEqual(len(slips),3)
        for t in slips:
            self.assertTrue(t["risky"])
            self.assertFalse(t["followed"])
            self.assertEqual(len({leg["event"] for leg in t["legs"]}),2)
            self.assertTrue(all(leg["price"]>=3 and leg["sample"]==120 for leg in t["legs"]))
        code=next(t["code"] for t in slips if t["code"].endswith("/karma"))
        desk=self.app.coupon_desk
        desk.show(False);desk.period.set("Tüm günler");desk.scope.set("Yüksek risk");desk.render()
        desk.listing.selection_set(code);desk.toggle_follow();desk.scope.set("Takibimdekiler");desk.render()
        self.assertEqual(list(desk.rows),[code])
        desk.toggle_follow();self.assertFalse(desk.rows)
        for key in games:
            research.observe({key:dict(games[key],state="4",hs=2,vs=1,half="")},now+7200,False)
        slips=coupons.tickets()
        self.assertEqual(next(t for t in slips if t["code"].endswith("/skor"))["status"],"Tuttu")
        self.assertEqual(next(t for t in slips if t["code"]==code)["status"],"Bekliyor")
        for key in games:
            research.observe({key:dict(games[key],state="4",hs=2,vs=1,half="0-0")},now+7300,False)
        self.assertTrue(all(t["status"]=="Tuttu" for t in coupons.tickets()))

    def test_high_odds_evidence(self):
        import high_odds as high
        from datetime import datetime
        now = datetime(2026,12,12,9,tzinfo=forecasts.TR).timestamp()
        prices = {high.HALF:{"2/1":[None,20],"1/1":[None,4]},high.SCORE:{"4:2":[None,45]},
                  "Toplam Gol":{"6+ gol":[None,6]},"Altı/Üstü 5,5":{"Üst":[None,7]}}
        game = dict(self.row, ts=now+3600, observed=now, odds=prices)
        board = dict(rows={"a":game,"b":dict(game,observed=now-3601),"c":dict(game,state="1")})
        examples = {(high.HALF,"2/1"):[(20,i<2) for i in range(30)]+[(30,True)]}
        with patch.object(high,"history",return_value=examples), patch.object(high.score_model,"predict",
                return_value={high.SCORE:[("4:2",.04,45,4,100)]}):
            rows = high.candidates(board,now)
        by_pick={r[3]:r for r in rows}
        self.assertEqual(len(rows),3)
        self.assertEqual(by_pick["2/1"][4:7],(20,2,30))
        self.assertIn("18.00–22.00",by_pick["2/1"][-1])
        self.assertEqual(by_pick["6+"][4:7],(7,4,100))
        self.assertIn("1-0-2",by_pick["4:2"][-1])

    def test_pilot_observations_and_returns(self):
        import pilot
        now = self.now
        day = macnet.day_of(now)
        from datetime import datetime
        kickoff = datetime.fromtimestamp(now, forecasts.TR).replace(hour=23,minute=59,second=59).timestamp()
        seen = kickoff-3600
        game = dict(self.row, league_id="108", state="0", ts=kickoff, observed=seen,
                    odds={"Toplam Gol":{"6+ gol":[None,4]}})
        pilot.observe({"a":game, "b":dict(game,league_id="11651")},seen,day)
        pilot.observe({"a":dict(game,odds={})},seen+10,day)
        self.assertEqual(pilot.coverage()[0][2:6], (1,0,0,1))
        leg = dict(event="a",pick="1",probability=.12,price=3,status="İsabet")
        ticket = dict(product="İddaa",title="A",created=0,status="Tuttu",legs=[leg])
        groups = list(pilot.performance([ticket,dict(ticket,title="B",created=1)]))
        single = next(r for r in groups if r[0]=="Tek seçim")
        self.assertEqual(single[3:6], (1,1,1))
        self.assertEqual(single[-1], "+200.0%")

    def test_extreme_coupons(self):
        from datetime import datetime
        import coupons
        now = datetime(2026, 12, 11, 9, tzinfo=forecasts.TR).timestamp()
        odds = {f"Altı/Üstü {i},5": {"Üst": [2, i]} for i in (3, 4, 5)}
        odds["Toplam Gol"] = {"6+ gol": [6, 8]}
        odds["İlk Yarı/Maç Sonucu"] = {s: [10, 12] for s in ("1/2", "2/1", "1/0", "2/0")}
        games = {k: dict(self.row, ts=now+3600, observed=now, odds=odds) for k in "abc"}
        games["stale"] = dict(games["a"], observed=now-3601)
        db.set_meta("macnet_board", json.dumps(dict(rows=games, received=now)))
        options = {"Maç Skoru": [(s, n/100, None, n, 100) for s,n in
                                 (("3:1", 12), ("3:2", 8), ("3:3", 5), ("0:0", 75))],
                   "İlk Yarı/Maç Sonucu": [(s, .05, 12, 5, 100) for s in ("1/2","2/1","1/X","2/X")]}
        with patch("score_model.predict", return_value=options):
            coupons.build(now)
            coupons.build(now+5)
        slips = [t for t in coupons.tickets() if "/risk/ek/" in t["code"]]
        self.assertEqual(len(slips), 4)
        for t in slips:
            self.assertEqual(t["created"], now)
            self.assertEqual(len({v["event"] for v in t["legs"]}), len(t["legs"]))
            self.assertTrue(all(v["event"] != "mac:stale" for v in t["legs"]))
        goal = next(t for t in slips if t["code"].endswith("/goller"))
        self.assertEqual([(v["hits"],v["price"]) for v in goal["legs"]], [(25,3),(13,4),(5,8)])
        self.assertEqual(goal["legs"][-1]["implied"], 1/8)
        for leg, total in zip(goal["legs"], (4, 4, 6)):
            event = leg["event"][4:]
            research.observe({event: dict(games[event], state="4", hs=total, vs=0, half="")}, now+7200, False)
        settled = next(t for t in coupons.tickets() if t["code"] == goal["code"])
        self.assertEqual([v["status"] for v in settled["legs"]], ["İsabet","Kaçtı","İsabet"])
        self.assertEqual(settled["status"], "Tutmadı")
        self.assertEqual(settled["legs"][0]["actual"], "4 gol")

    def test_stadium_selection_and_terminal(self):
        desk=self.app.tab_bulletin
        desk.quick("Tümü")
        self.assertEqual(desk.stadium.row["home"],"Ev")
        self.assertEqual(desk.terminal.quotes[0]["text"],"1.80")
        desk.search.set("eşleşmeyen takım")
        self.assertIsNone(desk.stadium.row)
        self.assertFalse(desk.terminal.points)
        self.assertEqual(desk.terminal.quotes[0]["text"],"–")

    def test_match_center_follow_and_observations(self):
        import match_center
        desk=self.app.tab_bulletin
        desk.quick("Tümü")
        desk.center.toggle("home")
        self.assertIn("ev",match_center.favourites()["teams"])
        desk.watch_only.set(True);desk.render()
        self.assertIn("a",desk.shown)
        init=dict(self.row,observed=100,state="1",hs="0",vs="0")
        match_center.record({"a":init})
        match_center.record({"a":dict(init,observed=102,hs="1")})
        match_center.record({"a":dict(init,observed=102,hs="1")})
        match_center.record({"a":dict(init,observed=101)})
        match_center.record({"a":dict(init,observed=103)})
        match_center.record({"a":dict(init,observed=104,state="2")})
        events=self.con.execute("SELECT title,followed FROM match_changes ORDER BY id").fetchall()
        self.assertEqual([tuple(r) for r in events],[("Skor değişti",1),("Skor düzeltmesi",1),("Devre arası",1)])
        self.assertEqual(match_center.period_scores(dict(init,state="4",half="1-0",hs=2,vs=2)),((1,0),(1,2)))
        self.assertEqual(match_center.period_scores(dict(init,state="7",half="0-0")),((0,0),None))
        desk.center.toggle("home")
        self.assertFalse(desk.shown)

    def test_standings_uses_published_rank_and_points(self):
        import league_table
        payload={"children":[{"name":"Lig","standings":{"entries":[{"team":{"displayName":"Ev"},
                "stats":[{"name":"rank","displayValue":"3"},{"name":"points","displayValue":"21"}]}]}}]}
        row=league_table.parse(payload)["rows"][0]
        self.assertEqual((row[0],row[1],row[-1]),("3","Ev","21"))
        self.assertEqual(row[2],"–")
        with self.assertRaises(ValueError):league_table.parse({})

    def test_public_odds_sources(self):
        import odds_radar as radar
        page='<select name="bookmaker"><option value="">Seç</option><option value="4">B\u200cwin</option></select>'
        self.assertEqual(radar.catalogue(page),["Bwin"])
        with self.assertRaises(ValueError):radar.lines("<html>Kaynak yüklenemedi</html>")
        self.assertEqual(radar.live_prices({"state":"upcoming"}),[])
        tab={"key":"total","title":"Totals","line":"2.5","labels":["Over"],"outcomes":["over"],
             "prices":[{"bookmaker":"A","odds":{"over":2.2},"opening":{"over":2.0}},
                       {"bookmaker":"B","odds":{"over":2.3},"opening":{}}]}
        other=dict(tab,line="3.5")
        data={"state":"live","match":{"home":"Ev","away":"Dep","league":"Lig","minute":45,"score":[1,0]},
              "tabs":[tab,other]}
        rows=radar.live_prices(data)
        self.assertEqual(len(rows),4)
        self.assertAlmostEqual(radar.movement(rows[0]),10)
        self.assertIsNone(radar.movement(rows[1]))
        self.assertEqual(len(radar.best_prices(rows)),2)
        self.assertTrue(all(v==2.3 for v in radar.best_prices(rows).values()))
        html='<table id="inplay_match_table"><tr data-match_id="1"><td class="match_status">42</td><td class="match_home"><a>Ev</a></td><td class="match_away"><a>Dep</a></td><td class="total_goals"><div class="match_total_goal_div">2.5 (3.5)</div></td></tr><tr data-match_id="2"><td class="match_status">FT</td></tr></table>'
        lines=radar.lines(html)
        self.assertEqual((len(lines),lines[0][1],lines[0][5]),(1,"Ev – Dep","2.5 (3.5)"))

    def test_archive_book_detection(self):
        import book_archive
        rows=[{"VCH":"2","VCD":"3","VCA":"4","BFDCH":"3","BFDCD":"3","BFDCA":"3","B365H":"","B365D":"","B365A":""}]
        self.assertEqual(book_archive.books_for(rows),{"VC Bet":"VC","Betfred":"BFD"})
        self.assertEqual(book_archive.local_rows("2526","T1"),[])
        db.set_meta("book_archive_2526T1",json.dumps(rows))
        self.assertEqual(book_archive.local_rows("2526","T1"),rows)

    def test_visible_filters(self):
        desk=self.app.tab_bulletin
        desk.quick("Tümü")
        desk.league_box.set("Başka lig");desk.set_league()
        self.assertFalse(desk.shown)
        desk.reset();desk.quick("Tümü")
        desk.low.set("1.75");desk.high.set("1.90");desk.add_rule()
        self.assertIn("a",desk.shown)
        desk.state_box.set("Canlı");desk.render();self.assertFalse(desk.shown)
        desk.reset();desk.quick("Tümü");desk.low.set("3");desk.high.set("2")
        self.assertFalse(desk.shown)

    def test_prediction_evidence(self):
        example=[self.now-86400,"Lig","Ev","Dep",{"1":2,"X":3,"2":4},2,1]
        pick=forecasts.nearest((.5,.3,.2),[((.5,.3,.2),"1",example)]*60)
        with self.con:
            forecasts.save_pick(self.con,"İddaa","x",[self.now+3600,"Lig","Ev","Dep"],pick)
        self.assertEqual(len(json.loads(self.con.execute("SELECT examples FROM model_examples").fetchone()[0])),60)
        self.app.open("report")
        self.app.reports.day.set("Son 30 gün")
        self.app.reports.render()
        self.assertEqual(len(self.app.reports.rows),1)


if __name__=="__main__":
    unittest.main()

