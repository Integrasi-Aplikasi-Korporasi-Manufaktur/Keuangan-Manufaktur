<script setup lang="ts">
import { computed } from "vue";

import TablePager from "../../components/TablePager.vue";
import { dashboard } from "../../store";
import { usePager } from "../../usePager";

const events = computed(() => dashboard.data?.audit);
const { page, pages, total, rows } = usePager(events);
</script>

<template>
  <section v-if="dashboard.data" class="panel" aria-labelledby="audit-title">
    <header class="panel-head">
      <h2 id="audit-title">Audit log</h2>
      <span class="count">{{ total }} peristiwa</span>
    </header>
    <p v-if="total === 0" class="panel-empty">Tidak ada audit pada filter ini.</p>
    <template v-else>
      <div class="table-wrap">
        <table class="table-secondary">
          <thead>
            <tr>
              <th scope="col">Aktor</th>
              <th scope="col">Aksi</th>
              <th scope="col">Request ID</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="event in rows" :key="event.request_id">
              <td class="nowrap">{{ event.who }}</td>
              <td>{{ event.what }}</td>
              <td class="mono">{{ event.request_id }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <TablePager :page="page" :pages="pages" :total="total" @update:page="page = $event" />
    </template>
  </section>
</template>
