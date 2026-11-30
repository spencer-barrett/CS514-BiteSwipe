import type { RestaurantHour } from "./types";

const DAY_NAMES = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
] as const;

export type DaySchedule = {
  dayOfWeek: number;
  dayName: string;
  intervals: string[];
};

function parseMinutes(timeStr: string): number {
  const [hours = 0, minutes = 0] = timeStr.split(":").map(Number);
  return hours * 60 + minutes;
}

export function formatTime(timeStr: string): string {
  const [rawHours = 0, rawMinutes = 0] = timeStr.split(":").map(Number);
  const period = rawHours >= 12 ? "PM" : "AM";
  const hour12 = rawHours % 12 === 0 ? 12 : rawHours % 12;
  const mins = String(rawMinutes).padStart(2, "0");
  return `${hour12}:${mins} ${period}`;
}

export function formatInterval(hour: RestaurantHour): string {
  if (
    hour.open_time === "00:00:00" &&
    hour.close_time === "00:00:00" &&
    hour.closes_next_day
  ) {
    return "Open 24 hours";
  }
  return `${formatTime(hour.open_time)} – ${formatTime(hour.close_time)}`;
}

export function buildWeeklySchedule(hours: RestaurantHour[]): DaySchedule[] {
  const byDay = new Map<number, RestaurantHour[]>();
  for (const h of hours) {
    const existing = byDay.get(h.day_of_week);
    if (existing) {
      existing.push(h);
    } else {
      byDay.set(h.day_of_week, [h]);
    }
  }

  return DAY_NAMES.map((dayName, dayOfWeek) => {
    const entries = (byDay.get(dayOfWeek) ?? [])
      .slice()
      .sort((a, b) => parseMinutes(a.open_time) - parseMinutes(b.open_time));
    return {
      dayOfWeek,
      dayName,
      intervals: entries.map(formatInterval),
    };
  });
}

export function isOpenNow(
  hours: RestaurantHour[],
  now: Date = new Date(),
): boolean | null {
  if (hours.length === 0) return null;

  const today = now.getDay();
  const yesterday = (today + 6) % 7;
  const nowMinutes = now.getHours() * 60 + now.getMinutes();

  for (const h of hours) {
    const open = parseMinutes(h.open_time);
    const close = parseMinutes(h.close_time);

    if (h.day_of_week === today) {
      if (h.closes_next_day) {
        if (nowMinutes >= open) return true;
      } else if (nowMinutes >= open && nowMinutes < close) {
        return true;
      }
    }

    if (h.day_of_week === yesterday && h.closes_next_day) {
      if (nowMinutes < close) return true;
    }
  }

  return false;
}
