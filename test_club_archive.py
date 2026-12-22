"""Offline archive regression checks; no network or display required."""
import csv
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import club_archive as archive


def match(**changes):
    row = dict.fromkeys(archive.MATCH_FIELDS, "")
    row.update(Division="F1",MatchDate="2000-07-28",HomeTeam="Marseille",AwayTeam="Troyes",
               HomeElo="1686.34",AwayElo="1586.57",Form5Home="0.0",Form5Away="0.0",
               FTHome="3.0",FTAway="1.0",FTResult="H",HTHome="2.0",HTAway="1.0",HTResult="H",
               OddHome="1.65",OddDraw="3.3",OddAway="4.3")
    row.update(changes)
    return row


class ClubArchiveTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name)
        self.db=self.folder/"club.db"
        self.m=self.folder/"Matches.csv"
        self.e=self.folder/"EloRatings.csv"
        self.write(self.m,archive.MATCH_FIELDS,[
            match(),match(),match(MatchDate="2000-07-29",HomeTeam="Paris SG",AwayTeam="Strasbourg",
                FTHome="1",FTAway="1",FTResult="A",HTHome="",HTAway="",OddHome="nan",OddDraw="1",OddAway=""),
            match(Division="T1",MatchDate="2025-05-01",HomeTeam="Fenerbahçe",AwayTeam="Galatasaray",
                  FTHome="0",FTAway="2",HTHome="1",HTAway="1",OddHome="3.1",OddDraw="3.2",OddAway="2.1"),
            match(MatchDate="not-a-date"),match(FTHome="-1"),
        ])
        self.write(self.e,("date","club","country","elo"),[
            dict(date="2000-07-01",club="Aachen",country="GER",elo="1453.60"),
            dict(date="2000-07-15",club="Aachen",country="GER",elo="1460.20"),
            dict(date="2000-07-15",club="Aachen",country="GER",elo="1460.20"),
            dict(date="2025-05-01",club="Fenerbahçe",country="TUR",elo="1700"),
            dict(date="2025-05-01",club="Invalid",country="TUR",elo="inf"),
        ])

    @staticmethod
    def write(path, fields, rows):
        with open(path,"w",encoding="utf-8-sig",newline="") as out:
            writer=csv.DictWriter(out,fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def load(self):
        return archive.import_files(self.m,self.e,path=self.db)

    def test_empty_then_import_and_coverage(self):
        self.assertEqual(archive.coverage(self.db),{})
        self.assertEqual(archive.matches(path=self.db),([],{}))
        result=self.load()
        self.assertEqual((result["match_count"],result["elo_count"],result["leagues"]),(3,3,2))
        self.assertEqual((result["rejected_matches"],result["duplicate_matches"],result["rejected_elo"],result["duplicate_elo"]),(2,1,1,1))
        self.assertEqual((result["first_match"],result["last_match"]),("2000-07-28","2025-05-01"))
        self.assertEqual((result["with_ms"],result["with_half"]),(2,1))
        self.assertEqual(archive.divisions(self.db),["F1","T1"])
        self.assertEqual(self.load()["match_count"],3)

    def test_filters_stats_and_values(self):
        self.load()
        rows, stats=archive.matches(path=self.db)
        self.assertEqual((stats["n"],stats["wins"],stats["draws"],stats["losses"],stats["btts"],stats["over25"]),(3,1,1,1,2,1))
        self.assertEqual(rows[0]["HomeTeam"],"Fenerbahçe")
        self.assertIsNone(rows[0]["HTHome"])  # inconsistent half score rejected
        self.assertIsNone(rows[1]["OddHome"])
        self.assertEqual(rows[1]["FTResult"],"D")
        self.assertEqual(rows[2]["Form5Home"],0)
        self.assertEqual(rows[2]["HomeElo"],1686.34)
        self.assertEqual(rows[2]["OddAway"],4.3)
        self.assertIsNone(rows[2]["HomeCorners"])
        self.assertEqual(archive.matches(path=self.db,team="Fenerbahce",opponent="Galatasaray")[1]["n"],1)
        self.assertEqual(archive.matches(path=self.db,team="Galatasaray",opponent="Fenerbahce")[1]["n"],1)
        self.assertEqual(archive.matches(path=self.db,team="Fenerbahce",opponent="Troyes")[1]["n"],0)
        self.assertEqual(archive.matches(path=self.db,division="F1",outcome="X")[1]["n"],1)
        self.assertEqual(archive.matches(path=self.db,start="2025-01-01",side="1",low=3,high=4)[1]["n"],1)
        self.assertEqual(archive.matches(path=self.db,team="%")[1]["n"],0)
        with self.assertRaises(ValueError):
            archive.matches(path=self.db,start="2025-01-01",end="2000-01-01")
        with patch.object(archive,"PAGE_SIZE",2):
            self.assertEqual(len(archive.matches(path=self.db,page=1)[0]),1)
            self.assertEqual(archive.matches(path=self.db,page=1)[1]["n"],3)

    def test_comparable_matches_only_prior_days(self):
        self.load()
        prices={"1":3.1,"X":3.2,"2":2.1}
        rows=archive.comparable_matches(prices,"2025-05-01",path=self.db)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["HomeTeam"],"Marseille")
        rows=archive.comparable_matches(prices,"2025-05-02",path=self.db)
        self.assertEqual(rows[0]["HomeTeam"],"Fenerbahçe")
        self.assertEqual(archive.comparable_matches({"1":2},"2025-05-02",path=self.db),[])

    def test_elo_history(self):
        self.load()
        rows,count=archive.elo_history("Aachen",country="ger",path=self.db)
        self.assertEqual(count,2)
        self.assertEqual(rows[0]["elo"],1460.2)
        self.assertEqual(archive.elo_history("Fenerbahce",path=self.db)[1],1)
        self.assertEqual(archive.elo_history("Aachen",end="2000-07-01",path=self.db)[1],1)

    def test_rollback_if_second_file_invalid(self):
        self.load()
        old=archive.coverage(self.db)
        self.write(self.m,archive.MATCH_FIELDS,[match(HomeTeam="New")])
        self.e.write_text("bad,headers\n1,2\n")
        with self.assertRaises(ValueError):
            self.load()
        self.assertEqual(archive.coverage(self.db),old)
        self.assertEqual(archive.matches(path=self.db,team="Marseille")[1]["n"],1)
        self.assertEqual(archive.matches(path=self.db,team="New")[1]["n"],0)

    def test_verified_download(self):
        data=b"abc,123\n"
        sha=hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
        out=self.folder/"file.csv"
        with patch.dict(archive.FILES,{"file.csv":(len(data),sha)}),patch.object(archive,"urlopen",return_value=io.BytesIO(data)):
            archive._download("file.csv",out,lambda _:None)
        self.assertEqual(out.read_bytes(),data)
        with patch.dict(archive.FILES,{"file.csv":(len(data),sha)}),patch.object(archive,"urlopen",return_value=io.BytesIO(b"bad")):
            with self.assertRaises(ValueError):
                archive._download("file.csv",out,lambda _:None)

if __name__=="__main__":
    unittest.main()
