export function trendTicks<T>(points: readonly T[], maxLabels = 11): T[] {
  if (points.length <= maxLabels) return [...points];
  return Array.from({length:maxLabels}, (_, i) =>
    points[Math.round(i*(points.length-1)/(maxLabels-1))]);
}

export function trendDate(period:string):string {
  const [year, month, day] = period.split('-');
  return day ? day+'.'+month : month+'.'+year.slice(-2);
}
