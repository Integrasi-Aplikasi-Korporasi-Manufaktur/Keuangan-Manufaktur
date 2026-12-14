<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";

import QueryFilters from "../../components/QueryFilters.vue";
import TabBar from "../../components/TabBar.vue";
import TablePager from "../../components/TablePager.vue";
import { format, moneyCell } from "../../format";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";
import { entryView } from "./journal";

const route = useRoute();
const tab = computed<"jurnal" | "audit">(() => (route.query.tab === "audit" ? "audit" : "jurnal"));
const periodQuery = computed(() =>
  typeof route.query.period === "string" ? { period: route.query.period } : ({} as Record<string, string>),
);

const entries = computed(() =>
  [...(dashboard.data?.journal ?? [])].sort((a, b) => b.date.localeCompare(a.date)).map(entryView),
);
const journalPager = usePager(entries);

const events = computed(() => dashboard.data?.audit);
const auditPager = usePager(events);
</script>

<template>
  <TabBar
    label="Jurnal atau audit"
    :tabs="[
      { to: { path: '/jurnal', query: periodQuery }, label: 'Jurnal', active: tab === 'jurnal' },
      { to: { path: '/jurnal', query: { ...periodQuery, tab: 'audit' } }, label: 'Audit log', active: tab === 'audit' },
    ]"
  />

  <QueryFilters :fields="[{ key: 'period', label: 'Periode', type: 'month' }]" />

  <template v-if="dashboard.data">
    <section v-if="tab === 'jurnal'" class="panel" aria-labelledby="jurnal-title">
      <header class="panel-head">
        <div>
          <h2 id="jurnal-title">Jurnal</h2>
          <p class="panel-sub">
            Debit di kiri, kredit di kanan. Aset dan beban bertambah di debit; utang, ekuitas, dan
            pendapatan bertambah di kredit.
          </p>
        </div>
        <span class="count">{{ journalPager.total.value }} entri</span>
      </header>
      <p v-if="journalPager.total.value === 0" class="panel-empty">
        Tidak ada jurnal pada periode ini. Coba periode lain.
      </p>
      <template v-else>
        <ol class="journal-entries">
          <li v-for="(entry, index) in journalPager.rows.value" :key="index" class="journal-entry">
            <header class="entry-head">
              <div>
                <h3>{{ entry.activity }}</h3>
                <p class="entry-ref">{{ entry.reference ? `${entry.reference} · ${entry.date}` : entry.date }}</p>
              </div>
              <p class="entry-total">
                <span v-if="entry.balanced">Debit = Kredit</span>
                <span v-else class="unbalanced">Selisih {{ moneyCell(entry.difference) }}</span>
                <span class="num">{{ moneyCell(entry.total) }}</span>
              </p>
            </header>

            <div class="entry-sides">
              <section class="entry-side" aria-label="Sisi debit">
                <h4>Debit</h4>
                <dl>
                  <div v-for="line in entry.debit" :key="line.account">
                    <dt>
                      {{ line.account }}
                      <span v-if="line.kind" class="kind"> · {{ line.kind }}</span>
                      <span v-if="line.count > 1" class="mult"> · {{ line.count }} baris</span>
                    </dt>
                    <dd>{{ format(line.amount) }}</dd>
                  </div>
                </dl>
              </section>

              <section class="entry-side credit" aria-label="Sisi kredit">
                <h4>Kredit</h4>
                <dl>
                  <div v-for="line in entry.credit" :key="line.account">
                    <dt>
                      {{ line.account }}
                      <span v-if="line.kind" class="kind"> · {{ line.kind }}</span>
                      <span v-if="line.count > 1" class="mult"> · {{ line.count }} baris</span>
                    </dt>
                    <dd>{{ format(line.amount) }}</dd>
                  </div>
                </dl>
              </section>
            </div>
          </li>
        </ol>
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
