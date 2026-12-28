import { listEventCategories } from "@/api-client/event-categories";
import { listProductCategories } from "@/api-client/product-categories";
import { failedToLoad, publicTransport } from "@/lib/api/publicTransport";
import { queryOptions, useQuery } from "@tanstack/react-query";
import { getLocale } from "@/paraglide/runtime";
import { type Category } from "@/api-types";
import { queryKeys } from "@/lib/query/queryKeys";

function categoriesQueryOptions(
  queryKey: readonly string[],
  listCategories: typeof listEventCategories | typeof listProductCategories,
) {
  return queryOptions({
    queryKey,
    queryFn: async () => {
      const data = await listCategories(
        {},
        {
          request: publicTransport(failedToLoad("categories")),
        },
      );
      return Array.isArray(data) ? data : [];
    },
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
}

export const eventCategoriesQueryOptions = categoriesQueryOptions(
  queryKeys.eventCategories,
  listEventCategories,
);

export const productCategoriesQueryOptions = categoriesQueryOptions(
  queryKeys.productCategories,
  listProductCategories,
);

/**
 * The label of a category for a visitor's language: that language when it has
 * text, else Dutch (as for event titles). `null` while the
 * categories are loading or when the key is unknown, so callers can omit the
 * label instead of showing a raw key.
 */
export function categoryLabel(
  categories: readonly Category[] | undefined,
  key: string,
  locale: string = getLocale(),
): string | null {
  const category = categories?.find((candidate) => candidate.key === key);
  if (!category) return null;
  const byLanguage = { nl: category.label_nl, fr: category.label_fr, en: category.label_en };
  const localized =
    locale === "nl" || locale === "fr" || locale === "en" ? byLanguage[locale] : null;
  return localized?.trim() || category.label_nl?.trim() || category.label || null;
}

export function useEventCategories() {
  return useQuery(eventCategoriesQueryOptions);
}

export function useProductCategories() {
  return useQuery(productCategoriesQueryOptions);
}
