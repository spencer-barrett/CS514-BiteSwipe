import type { RestaurantHour } from "./types";

export const RESTAURANT_TIME_ZONE = "America/Los_Angeles";

const DAY_NAMES = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
] as const;

const SHORT_WEEKDAY_TO_DOW: Record<string, number> = {
  Sun: 0,
  Mon: 1,
  Tue: 2,
  Wed: 3,
  Thu: 4,
  Fri: 5,
  Sat: 6,
};

export type DaySchedule = {
  dayOfWeek: number;
  dayName: string;
  intervals: string[];
};

function parseMinutes(timeStr: string): number {
  const [hours = 0, minutes = 0] = timeStr.split(":").map(Number);
  return hours * 60 + minutes;
}

function getTimeInZone(
  now: Date,
  timeZone: string,
): { dayOfWeek: number; minutes: number } {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(now);

  let weekday = "";
  let hour = 0;
  let minute = 0;

  for (const part of parts) {
    if (part.type === "weekday") weekday = part.value;
    else if (part.type === "hour") hour = Number(part.value) % 24;
    else if (part.type === "minute") minute = Number(part.value);
  }

  return {
    dayOfWeek: SHORT_WEEKDAY_TO_DOW[weekday] ?? now.getDay(),
    minutes: hour * 60 + minute,
  };
}

export function getRestaurantDayOfWeek(
  now: Date = new Date(),
  timeZone: string = RESTAURANT_TIME_ZONE,
): number {
  return getTimeInZone(now, timeZone).dayOfWeek;
}

export function formatTime(timeStr: string): string {
  const [rawHours = 0, rawMinutes = 0] = timeStr.split(":").map(Number);
  const period = rawHours >= 12 ? "PM" : "AM";
  const hour12 = rawHours % 12 === 0 ? 12 : rawHours % 12;
  const mins = String(rawMinutes).padStart(2, "0");
  return `${hour12}:${mins} ${period}`;
}

function isOpen24Hours(hour: RestaurantHour): boolean {
  return (
    hour.open_time === "00:00:00" &&
    ((hour.close_time === "00:00:00" && hour.closes_next_day) ||
      hour.close_time === "23:59:00")
  );
}

export function formatInterval(hour: RestaurantHour): string {
  if (isOpen24Hours(hour)) {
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
  timeZone: string = RESTAURANT_TIME_ZONE,
): boolean | null {
  if (hours.length === 0) return null;

  const { dayOfWeek: today, minutes: nowMinutes } = getTimeInZone(
    now,
    timeZone,
  );
  const yesterday = (today + 6) % 7;

  for (const h of hours) {
    if (h.day_of_week === today && isOpen24Hours(h)) {
      return true;
    }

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
