"""Deterministic geographic assignment agent. No LLM or API key required."""
import argparse, csv, json, math, re, sqlite3
from dataclasses import dataclass, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB = ROOT / "zip_assignments.sqlite3"

def normalize_zip(value):
    value = str(value).strip()
    if not re.fullmatch(r"[0-9]{5}(?:-[0-9]{4})?", value):
        raise ValueError("Enter a five-digit US ZIP code (or ZIP+4).")
    return value[:5]

def miles(a, b, c, d):
    p, q = math.radians(a), math.radians(c)
    x = math.sin((q-p)/2)**2 + math.cos(p)*math.cos(q)*math.sin(math.radians(d-b)/2)**2
    return 3958.76 * 2 * math.asin(math.sqrt(min(1, max(0, x))))

@dataclass(frozen=True)
class Location:
    city: str
    state: str
    latitude: float
    longitude: float

    def __post_init__(self):
        if not (-90 <= self.latitude <= 90 and -180 <= self.longitude <= 180):
            raise ValueError("Invalid latitude or longitude.")

    @property
    def region(self):
        state = self.state.strip().upper()
        return ("Philadelphia" if self.city.strip().casefold() == "philadelphia" else "Pennsylvania suburbs") if state == "PA" else {"NJ":"New Jersey","DE":"Delaware"}.get(state, "")

def lookup_zip(zipcode):
    try:
        import pgeocode
    except ImportError as e:
        raise ValueError("Install pgeocode or provide ZIP centroid coordinates manually.") from e
    try:
        row = pgeocode.Nominatim("us").query_postal_code(zipcode)
        location = Location(str(row.place_name), str(row.state_code), float(row.latitude), float(row.longitude))
    except Exception as e:
        raise ValueError("ZIP lookup failed or no valid centroid was found. Check the ZIP or enter verified coordinates manually.") from e
    return location

class Agent:
    def __init__(self, db=DB, data=DATA, lookup=lookup_zip, max_miles=30, margin_miles=2):
        self.db, self.lookup = str(db), lookup
        self.max_miles, self.margin_miles = max_miles, margin_miles
        with open(Path(data)/"clusters.csv", newline="", encoding="utf-8-sig") as f:
            self.clusters = {int(r["Cluster"]):r for r in csv.DictReader(f)}
        self.history = {}
        with open(Path(data)/"zip_history.csv", newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                self.history.setdefault(r["Zip"], {})[int(r["Cluster"])] = int(r["Members"])
        with sqlite3.connect(self.db) as con:
            con.execute("""CREATE TABLE IF NOT EXISTS assignments (
                zip TEXT PRIMARY KEY, cluster INTEGER NOT NULL, method TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")

    def saved(self, z):
        with sqlite3.connect(self.db) as con:
            return con.execute("SELECT cluster,method FROM assignments WHERE zip=?", (z,)).fetchone()

    def rank(self, location, candidates):
        return sorted((miles(location.latitude,location.longitude,float(self.clusters[c]["Center_Lat"]),
                             float(self.clusters[c]["Center_Lon"])),c) for c in candidates)

    def recommend(self, zipcode, location=None):
        z = normalize_zip(zipcode)
        def result(cluster, method, review=False, reason="", ranked=()):
            return dict(zip=z, cluster=cluster, method=method, review_required=review,
                        reason=reason, location=asdict(location) if location else None,
                        alternatives=[{"cluster":c,"miles":round(d,2)} for d,c in ranked[:3]],
                        main_areas=self.clusters[cluster]["Main_Areas"] if cluster else None)
        saved = self.saved(z)
        if saved:
            return result(saved[0], "saved", reason="Previously recorded assignment.")
        history = self.history.get(z,{})
        if len(history)==1:
            return result(next(iter(history)), "existing_zip", reason="Matches the established ZIP assignment.")
        if history:
            top = max(history.values())
            leaders = [c for c,n in history.items() if n==top]
            if len(leaders)==1:
                return result(leaders[0],"historical_conflict",True,
                              f"ZIP appears in multiple clusters: {history}. Majority recommended.")
            if location is None:
                try: location=self.lookup(z)
                except ValueError:
                    return result(None,"historical_conflict",True,
                                  f"Tied historical assignments: {history}. Verify location or choose manually.")
            ranked = self.rank(location,leaders)
            return result(ranked[0][1],"historical_conflict",True,
                          f"Tied historical assignments: {history}. Closest tied center suggested.",ranked)
        if location is None:
            location = self.lookup(z)
        eligible = [c for c,r in self.clusters.items() if location.region in r["Eligible_Regions"].split("|")]
        if not eligible:
            return result(None,"outside_region",True,"ZIP is outside the fellowship's supported geographic regions.")
        ranked = self.rank(location,eligible)
        d,c = ranked[0]
        far = d > self.max_miles
        close = len(ranked)>1 and ranked[1][0]-d < self.margin_miles
        reason = ("Closest eligible cluster center. " +
                  ("Beyond the configured distance limit. " if far else "") +
                  ("Two centers are nearly equidistant; review suggested." if close else ""))
        return result(c,"nearest_center",far or close,reason.strip(),ranked)

    def assign(self, zipcode, location=None):
        """Recommend and persist automatically when no review is required."""
        rec = self.recommend(zipcode,location)
        if rec["review_required"] or rec["cluster"] is None:
            return {**rec,"saved":False}
        self.record(rec["zip"],rec["cluster"],rec["method"])
        return {**rec,"saved":True}

    def record(self, zipcode, cluster, method="manual_review"):
        z = normalize_zip(zipcode)
        cluster = int(cluster)
        if cluster not in self.clusters:
            raise ValueError("Unknown cluster.")
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT OR IGNORE INTO assignments(zip,cluster,method) VALUES(?,?,?)",(z,cluster,method))
            existing = con.execute("SELECT cluster FROM assignments WHERE zip=?",(z,)).fetchone()[0]
            if existing != cluster:
                raise ValueError(f"ZIP already assigned to cluster {existing}; no changes made.")

    def export_rows(self):
        with sqlite3.connect(self.db) as con:
            return list(con.execute("SELECT zip,cluster,method,created_at FROM assignments ORDER BY zip"))

def main():
    p=argparse.ArgumentParser(description="Fellowship ZIP assignment agent")
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("assign","recommend"):
        cmd=sub.add_parser(name);cmd.add_argument("zip")
        cmd.add_argument("--location",nargs=4,metavar=("CITY","STATE","LAT","LON"))
    cmd=sub.add_parser("review");cmd.add_argument("zip");cmd.add_argument("cluster",type=int)
    cmd=sub.add_parser("batch");cmd.add_argument("csv_file",help="CSV with Zip column");cmd.add_argument("--output",default="batch_results.csv")
    cmd=sub.add_parser("export");cmd.add_argument("--output",default="zip_assignments.csv")
    args=p.parse_args(); agent=Agent()
    try:
        if args.command in ("assign","recommend"):
            location=Location(args.location[0],args.location[1],float(args.location[2]),float(args.location[3])) if args.location else None
            print(json.dumps(getattr(agent,args.command)(args.zip,location),indent=2))
        elif args.command=="review":
            agent.record(args.zip,args.cluster);print("Assignment recorded.")
        elif args.command=="batch":
            with open(args.csv_file,encoding="utf-8-sig",newline="") as src,open(args.output,"w",newline="",encoding="utf-8") as dst:
                reader=csv.DictReader(src)
                if "Zip" not in (reader.fieldnames or []): raise ValueError("Input CSV needs a Zip column.")
                writer=csv.DictWriter(dst,fieldnames=["Zip","Cluster","Saved","Review_required","Method","Reason"]);writer.writeheader()
                for row in reader:
                    try:
                        r=agent.assign(row["Zip"])
                        writer.writerow(dict(Zip=r["zip"],Cluster=r["cluster"],Saved=r["saved"],Review_required=r["review_required"],Method=r["method"],Reason=r["reason"]))
                    except ValueError as e:
                        writer.writerow(dict(Zip=row["Zip"],Saved=False,Review_required=True,Method="error",Reason=str(e)))
            print("Batch results:",args.output)
        else:
            with open(args.output,"w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(["Zip","Cluster","Method","Created_UTC"]);w.writerows(agent.export_rows())
            print("Exported:",args.output)
    except ValueError as e:
        p.exit(2,f"Error: {e}\n")
if __name__=="__main__": main()
