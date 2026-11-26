"""python -m kimball   (uses DATABASE_URL; rebuilds the stg and dw schemas)"""
from kimball.load import connect, counts, load_day, load_month
from kimball.questions import QUESTIONS, ask
from kimball.sources import DAYS, lost_sales_lines


def main() -> None:
    con = connect()
    loads = load_month(con)
    print("== daily loads (rows added)")
    for d, r in loads:
        if d.day in (1, 2, 10, 15, 17, 20, 31):
            print(d, r)
    print("totals", counts(con), f"| sales lines lost to stockouts at source: {lost_sales_lines()}")
    replay = {k: 0 for k in counts(con)}
    for d in DAYS:
        for k, v in load_day(con, d).items():
            replay[k] += v
    print("replaying all 31 days adds:", replay)
    for name in QUESTIONS:
        cols, rows = ask(con, name)
        print(f"\n== {name}\n   {cols}")
        for r in rows:
            print("  ", tuple(str(x) for x in r))


if __name__ == "__main__":
    main()
