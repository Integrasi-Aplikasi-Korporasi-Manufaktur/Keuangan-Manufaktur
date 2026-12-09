const money = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 0 });

export const format = (value: number) => money.format(value);

export const moneyCell = (value: number) => `Rp ${format(value)}`;
