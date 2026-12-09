<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

import QueryFilters from "../../components/QueryFilters.vue";
import TabBar from "../../components/TabBar.vue";
import TablePager from "../../components/TablePager.vue";
import { format } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const route = useRoute();
const tab = computed<"jurnal" | "audit">(() => (route.query.tab === "audit" ? "audit" : "jurnal"));
const periodQuery = computed(() =>
  typeof route.query.period === "string" ? { period: route.query.period } : ({} as Record<string, string>),
);

const entries = computed(() =>
  [...(dashboard.data?.journal ?? [])].sort((a, b) => b.date.localeCompare(a.date)),
);
const journalPager = usePager(entries);

const events = computed(() => dashboard.data?.audit);
const auditPager = usePager(events);

const amount = (value: number) => (value ? format(value) : "");
</script>

<template>
  <TabBar
    label="Jurnal atau audit"
    :tabs="[
      { to: { path: '/jurnal', query: periodQuery }, label: 'Jurnal', active: tab === 'jurnal', count: journalPager.total.value },
      { to: { path: '/jurnal', query: { ...periodQuery, tab: 'audit' } }, label: 'Audit log', active: tab === 'audit', count: auditPager.total.value },
    ]"
  />

  <QueryFilters :fields="[{ key: 'period', label: 'Periode', placeholder: 'YYYY-MM' }]" />

  <template v-if="dashboard.data">
    <section v-if="tab === 'jurnal'" class="panel" aria-labelledby="jurnal-title">
      <header class="panel-head">
        <div>
          <h2 id="jurnal-title">Jurnal</h2>
          <p class="panel-sub">Setiap transaksi menghasilkan satu entri dengan debit dan kredit sama besar. Terbaru di atas.</p>
        </div>
        <span class="count">{{ journalPager.total.value }} entri</span>
      </header>
      <p v-if="journalPager.total.value === 0" class="panel-empty">
        Tidak ada jurnal pada periode ini. Coba periode lain.
      </p>
      <template v-else>
        <div class="table-wrap">
          <table class="ledger">
            <thead>
              <tr>
                <th scope="col">Tanggal</th>
                <th scope="col">Keterangan</th>
                <th scope="col">Akun</th>
                <th scope="col" class="num">Debit</th>
                <th scope="col" class="num">Kredit</th>
              </tr>
            </thead>
            <tbody v-for="(entry, index) in journalPager.rows.value" :key="index" class="entry">
              <tr v-for="(line, lineIndex) in entry.lines" :key="lineIndex">
                <td v-if="lineIndex === 0" :rowspan="entry.lines.length" class="nowrap entry-date">
                  {{ entry.date }}<span class="muted block">{{ entry.period }}</span>
                </td>
                <td v-if="lineIndex === 0" :rowspan="entry.lines.length" class="entry-memo">{{ entry.memo }}</td>
                <td class="acct" :class="{ credit: line.credit > 0 }">{{ line.account }}</td>
                <td class="num">{{ amount(line.debit) }}</td>
                <td class="num">{{ amount(line.credit) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager
          :page="journalPager.page.value"
          :pages="journalPager.pages.value"
          :total="journalPager.total.value"
          @update:page="journalPager.page.value = $event"
        />
      </template>
    </section>

    <section v-else class="panel" aria-labelledby="audit-title">
      <header class="panel-head">
        <div>
          <h2 id="audit-title">Audit log</h2>
          <p class="panel-sub">
            Setiap perubahan saldo atau status uang: siapa (klien), aksi apa, dan request ID untuk ditelusuri di log mitra.
          </p>
        </div>
        <span class="count">{{ auditPager.total.value }} peristiwa</span>
      </header>
      <p v-if="auditPager.total.value === 0" class="panel-empty">Tidak ada audit pada filter ini.</p>
      <template v-else>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Aktor</th>
                <th scope="col">Aksi</th>
                <th scope="col">Request ID</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(event, index) in auditPager.rows.value" :key="`${event.request_id}-${index}`">
                <td class="nowrap strong">{{ event.who }}</td>
                <td>{{ event.what }}</td>
                <td class="mono">{{ event.request_id }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <TablePager
          :page="auditPager.page.value"
          :pages="auditPager.pages.value"
          :total="auditPager.total.value"
          @update:page="auditPager.page.value = $event"
        />
      </template>
    </section>
  </template>
</template>
