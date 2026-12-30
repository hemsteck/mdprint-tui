"""Item 220: paper planner and calendar generator with holidays and binding-aware pagination."""

from __future__ import annotations

import calendar
import datetime as dt
import json
from dataclasses import dataclass

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def easter_sunday(year):
    """Gregorian Easter Sunday (Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month = (h + ell - 7 * m + 114) // 31
    day = ((h + ell - 7 * m + 114) % 31) + 1
    return dt.date(year, month, day)


def builtin_holidays(year, region="DE"):
    """Named public holidays for DE/US and common Christian movable feasts."""
    easter = easter_sunday(year)
    region = str(region or "DE").upper()
    holidays = {
        easter: "Easter Sunday",
        easter - dt.timedelta(days=2): "Good Friday",
        easter + dt.timedelta(days=1): "Easter Monday",
        easter + dt.timedelta(days=39): "Ascension Day",
        easter + dt.timedelta(days=50): "Whit Monday",
        dt.date(year, 12, 25): "Christmas Day",
        dt.date(year, 12, 26): "Boxing Day",
        dt.date(year, 1, 1): "New Year",
    }
    if region in {"DE", "GERMANY", "DACH"}:
        holidays.update(
            {dt.date(year, 5, 1): "Labour Day", dt.date(year, 10, 3): "German Unity Day"}
        )
        if region != "US":
            holidays[dt.date(year, 12, 24)] = "Christmas Eve"
    if region in {"US", "USA"}:
        holidays.update(
            {dt.date(year, 7, 4): "Independence Day", dt.date(year, 11, 11): "Veterans Day"}
        )
        holidays[dt.date(year, 1, 1)] = "New Year's Day"
    return holidays


def holiday_map(year, region="DE", custom=None):
    """Merge built-in and custom holidays; custom can be {'YYYY-MM-DD': name} or dates."""
    holidays = builtin_holidays(year, region)
    if custom:
        if isinstance(custom, dict):
            for key, value in custom.items():
                date_value = key if isinstance(key, dt.date) else dt.date.fromisoformat(str(key))
                holidays[date_value] = str(value)
        else:
            for key in custom:
                date_value = key if isinstance(key, dt.date) else dt.date.fromisoformat(str(key))
                holidays.setdefault(date_value, "Holiday")
    return holidays


def calendar_weeks(year, month, holidays=None):
    """Return month rows of Monday-start weeks as lists of dict day/kind/label."""
    holidays = holidays or {}
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(int(year), int(month))
    rows = []
    for week in weeks:
        row = []
        for day in week:
            if day.month != month:
                row.append(
                    {"day": day, "in_month": False, "holiday": "", "weekend": day.weekday() >= 5}
                )
            else:
                row.append(
                    {
                        "day": day,
                        "in_month": True,
                        "holiday": holidays.get(day, ""),
                        "weekend": day.weekday() >= 5,
                    }
                )
        rows.append(row)
    return rows


@dataclass
class Binding:
    edge: str = "left"
    duplex: bool = True
    page_size: str = "A4"
    gutter_mm: float = 12.0
    mirror_margins: bool = True

    def as_dict(self):
        return {
            "edge": self.edge,
            "duplex": self.duplex,
            "page_size": self.page_size,
            "gutter_mm": self.gutter_mm,
            "mirror_margins": self.mirror_margins,
        }


def binding_metadata(binding):
    edge = str(getattr(binding, "edge", "left") or "left")
    return {
        "binding_edge": edge,
        "duplex": bool(getattr(binding, "duplex", True)),
        "page_size": getattr(binding, "page_size", "A4"),
        "gutter_mm": float(getattr(binding, "gutter_mm", 12.0)),
        "mirror_margins": bool(getattr(binding, "mirror_margins", True)),
        "odd_pages_inner": "left" if edge == "left" else "right",
        "even_pages_inner": "right" if edge == "left" else "left",
    }


def _month_grid(year, month, holidays, title=True):
    lines = []
    if title:
        lines.append(f"## {calendar.month_name[month]} {year}")
    lines += [
        "| Mon | Tue | Wed | Thu | Fri | Sat | Sun |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for week in calendar_weeks(year, month, holidays):
        cells = []
        for cell in week:
            label = str(cell["day"].day) if cell["in_month"] else ""
            if cell["holiday"] and cell["in_month"]:
                label += f" · {cell['holiday']}"
            cells.append(label)
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def _holiday_list(year, holidays):
    lines = ["### Holidays and key dates", ""]
    for day in sorted(day for day in holidays if day.year == year):
        lines.append(f"- **{day.isoformat()}** ({day.strftime('%a')}) · {holidays[day]}")
    return lines


def _week_spread(
    start,
    holidays,
    slots=("08:00", "09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00"),
    goals=True,
):
    lines = [f"## Week of {start.isoformat()}", ""]
    if goals:
        lines += ["**Top 3 priorities this week**", "1. ", "2. ", "3. ", ""]
    for offset in range(7):
        day = start + dt.timedelta(days=offset)
        holiday = holidays.get(day)
        suffix = f" · {holiday}" if holiday else ""
        lines += [
            f"### {day.strftime('%A')} {day.isoformat()}{suffix}",
            "",
            "| Time | Appointment / focus | Notes |",
            "| --- | --- | --- |",
        ]
        for slot in slots:
            lines.append(f"| {slot} |  |  |")
        lines += ["", "**Tasks:**", "- [ ] ", "- [ ] ", ""]
    return lines


def _habit_tracker(year, month, habits):
    import calendar as cal

    days = cal.monthrange(int(year), int(month))[1]
    header = "| Habit | " + " | ".join(str(day) for day in range(1, days + 1)) + " | Total |"
    divider = "| --- | " + " | ".join(["---"] * days) + " | --- |"
    lines = [f"## Habit tracker · {calendar.month_name[month]} {year}", "", header, divider]
    for habit in habits or ["Habit 1", "Habit 2", "Habit 3"]:
        lines.append("| " + str(habit) + " | " + " | ".join(["☐"] * days) + " |  |")
    return lines


def _appointments(year, month, holidays, days=(1, 2, 3, 4, 5)):
    lines = [f"## Appointment sheets · {calendar.month_name[month]} {year}", ""]
    for day_num in days:
        try:
            day = dt.date(int(year), int(month), int(day_num))
        except ValueError:
            continue
        suffix = f" · {holidays[day]}" if day in holidays else ""
        lines += [
            f"### {day.strftime('%A')} {day.isoformat()}{suffix}",
            "",
            "| Time | Who / what | Location / phone |",
            "| --- | --- | --- |",
            "| 08:00 |  |  |",
            "| 10:00 |  |  |",
            "| 12:00 |  |  |",
            "| 14:00 |  |  |",
            "| 16:00 |  |  |",
            "",
        ]
    return lines


def _notebook(template="lined", count=4):
    lines = []
    for index in range(1, int(count) + 1):
        lines += [f"## Notes · page {index}", ""]
        if template == "grid":
            lines += ["|  |  |  |  |  |", "| --- | --- | --- | --- | --- |"] + [
                "|  |  |  |  |  |"
            ] * 12
        elif template == "dotted":
            lines += ["·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·  ·", ""] * 6
        else:
            lines += ["---", ""] * 8
    return lines


def generate_planner(
    kind="month",
    *,
    year=None,
    month=1,
    start_date=None,
    weeks=4,
    region="DE",
    custom_holidays=None,
    title="",
    habits=None,
    template="lined",
    count=4,
    pages=3,
    binding=None,
    duplex=True,
):
    """Generate printable planner Markdown; sections separated by pagebreak fences."""
    today = dt.date.today()
    year = int(year or today.year)
    month = max(1, min(12, int(month or 1)))
    holidays = holiday_map(year, region, custom_holidays)
    binding = binding or Binding(duplex=duplex)
    title = title or f"{calendar.month_name[month]} {year} planner"
    sections = []
    if kind == "year":
        sections.append(
            [f"# {title}", "", f"Year overview {year} · region {region}", ""]
            + _holiday_list(year, holidays)
        )
        for m in range(1, 13):
            sections.append(_month_grid(year, m, holidays))
    elif kind == "month":
        sections.append(
            [f"# {title}", ""]
            + _month_grid(year, month, holidays, title=False)
            + [""]
            + _holiday_list(year, holidays)
        )
        sections.append(_habit_tracker(year, month, habits))
        sections.append(_appointments(year, month, holidays))
    elif kind == "week":
        start = (
            start_date
            if isinstance(start_date, dt.date)
            else (dt.date.fromisoformat(start_date) if start_date else dt.date(year, month, 1))
        )
        start -= dt.timedelta(days=start.weekday())
        sections.append([f"# {title}", ""])
        for week in range(max(1, int(weeks))):
            sections.append(_week_spread(start + dt.timedelta(days=7 * week), holidays))
    elif kind == "habit":
        sections.append([f"# {title}", ""] + _habit_tracker(year, month, habits))
    elif kind == "appointments":
        sections.append(
            [f"# {title}", ""]
            + _appointments(
                year, month, holidays, days=range(1, min(29, max(5, int(count) * 5)) + 1)
            )
        )
    elif kind == "notebook":
        sections.append([f"# {title}", ""])
        for _ in range(max(1, int(pages))):
            sections.append(_notebook(template, count))
    else:
        sections.append([f"# {title}", ""] + _month_grid(year, month, holidays))
    lines = []
    for index, section in enumerate(sections):
        if index:
            lines += ["```pagebreak", ""]
        lines.extend(section)
        lines.append("")
    meta = {
        "planner_kind": kind,
        "year": year,
        "month": month,
        "region": region,
        "pages": len(sections),
        "binding": binding_metadata(binding),
        "holidays": {day.isoformat(): name for day, name in sorted(holidays.items())},
    }
    return {
        "markdown": "\n".join(lines).rstrip() + "\n",
        "metadata": meta,
        "holidays": meta["holidays"],
    }


def write_planner(result, path):
    from pathlib import Path

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result["markdown"], encoding="utf-8")
    job = {
        "inputs": [str(path)],
        "content": {"page_breaks": True},
        "sheet": {"paper": "A4"},
        "metadata": result["metadata"],
    }
    (path.with_suffix(".job.json")).write_text(json.dumps(job, indent=2) + "\n", encoding="utf-8")
    return {
        "markdown": str(path),
        "job": str(path.with_suffix(".job.json")),
        "pages": result["metadata"]["pages"],
    }


__all__ = [
    "Binding",
    "builtin_holidays",
    "binding_metadata",
    "calendar_weeks",
    "easter_sunday",
    "generate_planner",
    "holiday_map",
    "write_planner",
]
