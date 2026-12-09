<script setup lang="ts">
import { computed } from "vue";

import QueryFilters from "../../components/QueryFilters.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import type { Line } from "../../types";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const entries = computed(() => dashboard.data?.journal);
const { page, pages, total, rows } = usePager(entries);
const lineAmount = (line: Line) =>
  line.debit ? `D ${format(line.debit)}` : line.credit ? `K ${format(line.credit)}` : "-";
</script>

<template>
  <QueryFilters :fields="[{ key: 'period', label: 'Periode', placeholder: 'YYYY-MM' }]" />

  <section v-if="dashboard.data" class="panel" aria-labelledby="jurnal-title">
    <header class="panel-head">
      <h2 id="jurnal-title">Jurnal</h2>
      <span class="count">{{ total }} entri</span>
    </header>
    <p v-if="total === 0" class="panel-empty">
      Tidak ada jurnal pada periode ini. Coba periode lain.
    </p>
    <template v-else>
      <div class="table-wrap">
        <table class="table-primary">
          <thead>
            <tr>
              <th scope="col" class="period-cell">Periode</th>
              <th scope="col">Tanggal</th>
              <th scope="col">Memo</th>
              <th scope="col">Baris</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(entry, index) in rows" :key="index">
              <td class="nowrap period-cell">{{ entry.period }}</td>
              <td class="nowrap muted">{{ entry.date }}</td>
              <td>{{ entry.memo }}</td>
              <td>
                <ul class="lines">
                  <li v-for="(line, lineIndex) in entry.lines" :key="lineIndex">
                    <span class="acct">{{ line.account }}</span>
                    <span class="amt">{{ lineAmount(line) }}</span>
                  </li>
                </ul>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager :page="page" :pages="pages" :total="total" @update:page="page = $event" />
    </template>
  </section>
</template>
