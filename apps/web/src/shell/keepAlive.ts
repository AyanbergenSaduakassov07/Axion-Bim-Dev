import { tabKey } from "./tabs.ts";

const PAGE_LIMIT = 3;

export function revisionPageKey(href: string): string | null {
  const key = tabKey(href);
  return /^\/revisions\/\d+\/(explorer|quality)$/.test(key) ? key : null;
}

export function rememberPage<Page extends { key: string }>(pages: readonly Page[], page: Page): Page[] {
  return [page, ...pages.filter(({ key }) => key !== page.key)].slice(0, PAGE_LIMIT);
}
