"""Source-specific native model and team context integration tests."""
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import club_archive
import pro_models
import test_club_archive as fixtures


class DesktopClubModelTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root=Path(folder.name)
        self.path=root/"club.db"
        self.addCleanup(patch.stopall)
        patch.dict("os.environ",{"ORAN_CLUB_DB":str(self.path)}).start()
        matches=root/"Matches.csv"
        elos=root/"EloRatings.csv"
        rows=[]
        for i in range(160):
            day=(date(2024,1,1)+timedelta(days=i)).isoformat()
            h,a=(2,0) if i%3==0 else ((1,1) if i%3==1 else (0,2))
            rows.append(fixtures.match(Division="T1",MatchDate=day,HomeTeam="Fenerbahçe",AwayTeam="Galatasaray",
                              FTHome=h,FTAway=a,HTHome="",HTAway="",OddHome="2.1",OddDraw="3.2",OddAway="3.5"))
        rows.append(fixtures.match(MatchDate="2099-01-01",HomeTeam="Future",AwayTeam="Unknown",FTHome=1,FTAway=0,
                          OddHome="2.1",OddDraw="3.2",OddAway="3.5"))
        fixtures.ClubArchiveTest.write(matches,club_archive.MATCH_FIELDS,rows)
        fixtures.ClubArchiveTest.write(elos,("date","club","country","elo"),[
            dict(date="2024-06-01",club="Fenerbahçe",country="TUR",elo=1700),
            dict(date="2024-06-01",club="Galatasaray",country="TUR",elo=1710),
            dict(date="2099-01-01",club="Fenerbahçe",country="TUR",elo=9999),
        ])
        club_archive.import_files(matches,elos)
        self.fixture=dict(ts=time.time()+3600,home="Fenerbahce",away="Galatasaray",state="0",
                          odds={"Maç Sonucu":{"1":[2.1,2.1],"X":[3.2,3.2],"2":[3.5,3.5]}})

    def test_club_model_does_not_blend_or_access_iddaa_archive(self):
        with patch("pro_models.score_model.examples",side_effect=AssertionError("Must not access other model source")):
            result=pro_models.explain(self.fixture,pro_models.CLUB_SOURCE)
        self.assertEqual(result["source"],pro_models.CLUB_SOURCE)
        self.assertEqual(result["n"],120)
        self.assertEqual(set(result["models"]),{"Piyasa","k-NN","Poisson","Dixon-Coles"})
        for probabilities in result["models"].values():
            self.assertAlmostEqual(sum(probabilities),1.0)
        halves=[stat for stat in result["stats"] if "/" in stat[0]]
        self.assertTrue(all(stat[2]==0 for stat in halves))
        self.assertEqual(pro_models.explain(dict(self.fixture,state="4"),pro_models.CLUB_SOURCE),{})

    def test_current_source_remains_default(self):
        with patch("pro_models.score_model.examples",return_value=[]) as old:
            result=pro_models.explain(self.fixture)
        old.assert_called_once()
        self.assertEqual(result["source"],pro_models.CURRENT_SOURCE)
        self.assertEqual(result["n"],0)

    def test_context_is_case_accent_normalized_cutoff_and_no_fuzzy_merge(self):
        context=club_archive.team_context("Fenerbahce","Galatasaray","2025-01-01")
        self.assertEqual([len(context[k]) for k in ("home","away","meetings")],[5,5,5])
        self.assertEqual(context["elo"]["home"]["elo"],1700)
        self.assertEqual(context["elo"]["away"]["elo"],1710)
        self.assertEqual(club_archive.team_context("Fener","Galatasaray","2025-01-01")["home"],[])
        early=club_archive.team_context("Fenerbahce","Galatasaray","2024-01-02")
        self.assertEqual(len(early["meetings"]),1)
        self.assertEqual(early["elo"],{})

    def test_backtest_source_is_independent_and_chronological(self):
        with patch("pro_models.score_model.examples",side_effect=AssertionError("Must not blend historical sources")):
            rows=pro_models.backtest(time.time(),pro_models.CLUB_SOURCE)
        self.assertEqual({r[0] for r in rows},{"Piyasa","k-NN","Poisson","Dixon-Coles"})
        self.assertTrue(all(0<r[1]<=100 and 0<=r[2]<=r[1] for r in rows))
        history=club_archive.model_history("2025-01-01")
        self.assertEqual(len(history),160)
        self.assertTrue(all(row["MatchDate"]<"2025-01-01" for row in history))

if __name__=="__main__":
    unittest.main()
