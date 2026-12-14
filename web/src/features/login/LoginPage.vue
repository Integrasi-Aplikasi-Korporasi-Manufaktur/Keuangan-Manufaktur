<script setup lang="ts">
import { ref } from "vue";

import { requestToken, ProblemError } from "../../api";
import { dashboard, setSession } from "../../store";
import type { Problem } from "../../types";

const CLIENTS = ["fin-demo", "fin-checker", "fin-manager", "crm-kel7", "scm-kel8", "hrm-kel12"];
const clientId = ref("fin-demo");
const secret = ref("demo");
const loading = ref(false);
const problem = ref<Problem | null>(dashboard.problem);

async function login() {
  loading.value = true;
  problem.value = null;
  try {
    const token = await requestToken(clientId.value, secret.value);
    setSession(token, clientId.value);
  } catch (error) {
    problem.value =
      error instanceof ProblemError
        ? error.problem
        : { code: "NETWORK_ERROR", message: "API tidak dapat dijangkau", request_id: "-" };
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <main class="login-page">
    <div class="login-shell">
      <div class="login-card">
        <section class="login-form" aria-label="Masuk dashboard">
          <div class="brand">
            <img class="wordmark wordmark-login" src="../../assets/img/pjm-mark.webp" alt="" />
            <div class="brandtext">
              <b>Panata Jaya Mandiri</b>
              <span>Divisi Keuangan</span>
            </div>
          </div>

          <p class="org">PT. Panata Jaya Mandiri · Divisi Keuangan</p>
          <h1>Keuangan</h1>
          <h2>Masuk</h2>
          <p class="lead">Token demo per divisi. Secret bawaan <code>demo</code>.</p>

          <p v-if="problem" class="alert" role="alert">
            <strong>{{ problem.code }}</strong> {{ problem.message }}
            <span class="rid">request_id: {{ problem.request_id }}</span>
          </p>

          <form class="auth-form" @submit.prevent="login">
            <label>
              Klien
              <select v-model="clientId">
                <option v-for="client in CLIENTS" :key="client" :value="client">{{ client }}</option>
              </select>
            </label>
            <label>
              Secret
              <input v-model="secret" type="password" autocomplete="current-password" required />
            </label>
            <button class="btn" type="submit" :disabled="loading">
              {{ loading ? "Memeriksa…" : "Masuk" }}
            </button>
          </form>
        </section>

        <figure class="login-visual">
          <img
            src="../../assets/img/parts.webp"
            alt="Komponen throttle body pada mesin kendaraan"
            width="1280"
            height="853"
          />
          <figcaption>
            Ilustrasi suku cadang otomotif. Foto: Shixart1985, CC BY 2.0, Wikimedia Commons.
          </figcaption>
        </figure>
      </div>
    </div>

    <footer class="login-credits">
      <p>
        Foto suku cadang oleh
        <a
          href="https://commons.wikimedia.org/wiki/File:Car_engine_part_shows_details_of_throttle_body_and_surrounding_components_during_a_repair_in_a_garage.jpg"
          target="_blank"
          rel="noreferrer"
          >Shixart1985</a
        >, CC BY 2.0, Wikimedia Commons. Ilustrasi, bukan aset PT. Panata Jaya Mandiri.
      </p>
    </footer>
  </main>
</template>
