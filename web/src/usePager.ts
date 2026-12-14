import { computed, ref, watch, type Ref } from "vue";

export const PAGE_SIZE = 20;

export function usePager<T>(source: Ref<T[] | undefined | null>, size = PAGE_SIZE) {
  const page = ref(1);
  const total = computed(() => source.value?.length ?? 0);
  const pages = computed(() => Math.max(1, Math.ceil(total.value / size)));
  watch(total, () => {
    page.value = 1;
  });
  watch(pages, (value) => {
    if (page.value > value) page.value = value;
  });
  const rows = computed(
    () => source.value?.slice((page.value - 1) * size, page.value * size) ?? [],
  );
  return { page, total, pages, rows, size };
}
