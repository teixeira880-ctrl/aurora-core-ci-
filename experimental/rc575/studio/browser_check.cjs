const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");

async function test() {
  const config = JSON.parse(fs.readFileSync(0, "utf8"));
  const { chromium } = require(config.playwright);
  const browser = await chromium.launch({executablePath: config.browser, headless: true});
  const checks = [];
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 900}});
    const errors = [];
    page.on("pageerror", error => errors.push(error.name));
    const landing = await page.goto(config.url);
    assert.equal(landing.status(), 200);
    assert.match(landing.headers()["content-security-policy"], /frame-ancestors 'none'/);
    const denied = await page.request.get(config.url + "/v1/state");
    assert.equal(denied.status(), 401);
    checks.push("page and scoped API protection");
    await page.getByText("Serviço local ativo", {exact: true}).waitFor();
    async function signIn(handle) {
      await page.getByRole("button", {name: "Entrar", exact: true}).click();
      await page.getByLabel("Token de identidade").fill(config.profiles[handle]);
      await page.getByRole("button", {name: "Ligar", exact: true}).click();
      await page.getByRole("button", {name: "Sair · " + handle, exact: true}).waitFor();
    }
    if (config.profiles) {
      await signIn("alice");
    } else {
      await page.getByRole("button", {name: "Configurar acesso"}).click();
      for (const [scope, token] of Object.entries(config.tokens)) {
        await page.locator('#tokens input[name="' + scope + '"]').fill(token);
      }
      await page.getByRole("button", {name: "Ligar", exact: true}).click();
    }
    await page.getByText("1 / 1 disponíveis", {exact: true}).waitFor();
    await page.screenshot({path: path.join(config.images, "studio-desktop.png"), fullPage: true});
    await page.getByLabel("Equipamento").selectOption("camera");
    await page.getByLabel("Responsável").fill("Operador de teste");
    await page.getByRole("button", {name: "Registar empréstimo"}).click();
    await page.getByText("Operador de teste", {exact: true}).waitFor();
    await page.getByText("0 / 1 disponíveis", {exact: true}).waitFor();
    checks.push("checkout persists and updates availability");
    await page.getByRole("button", {name: "Devolver", exact: true}).click();
    await page.getByText("Equipamento devolvido.", {exact: true}).waitFor();
    await page.getByText("Não há empréstimos ativos.", {exact: true}).waitFor();
    await page.getByText("1 / 1 disponíveis", {exact: true}).waitFor();
    checks.push("return restores inventory");

    await page.getByRole("button", {name: "Ciência", exact: true}).click();
    await page.getByRole("button", {name: "Calcular", exact: true}).click();
    await page.locator("#science-result").getByText("2", {exact: true}).waitFor();
    await page.getByLabel("Operação").selectOption("integral");
    await page.getByRole("button", {name: "Calcular", exact: true}).click();
    await page.locator("#science-result").getByText("8/3", {exact: true}).waitFor();
    checks.push("derivative and integral through the form");

    await page.getByRole("button", {name: "Investigação", exact: true}).click();
    await page.getByLabel("Termos de pesquisa").fill("memória transacionais");
    await page.getByRole("button", {name: "Pesquisar", exact: true}).click();
    await page.getByText(/Registos transacionais/).waitFor();
    await page.getByText(/SHA-256 [a-f0-9]{64}/).waitFor();
    checks.push("research quote and checksum");

    await page.getByRole("button", {name: "Memória", exact: true}).click();
    await page.getByLabel("Identificador da competência").fill(config.skill);
    await page.getByRole("button", {name: "Consultar", exact: true}).click();
    await page.getByRole("heading", {name: "total", exact: true}).waitFor();
    checks.push("validated skill retrieved");

    if (config.operators) {
      await page.getByRole("button", {name: "Programação", exact: true}).click();
      await page.getByLabel("Tarefa", {exact: true}).fill("Some os inteiros.");
      await page.getByLabel("Nome da função").fill("total");
      await page.getByRole("button", {name: "Gerar e verificar", exact: true}).click();
      await page.getByText("0 de 1 casos aprovados", {exact: true}).waitFor();
      await page.getByRole("button", {name: "Tentar corrigir", exact: true}).click();
      await page.getByText("1 de 1 casos aprovados", {exact: true}).waitFor();
      await page.getByText(/^Rascunho anterior [a-f0-9]{32}$/).waitFor();
      checks.push("programming draft repair is verified and versioned");
      await page.screenshot({path: path.join(config.images, "studio-programacao.png"), fullPage: true});
      await page.getByRole("button", {name: "Conversa", exact: true}).click();
      await page.getByLabel("Mensagem").fill("Mensagem privada");
      await page.getByRole("button", {name: "Enviar", exact: true}).click();
      await page.getByText("Resposta de ensaio", {exact: true}).waitFor();
      checks.push("chat text stored and shown in operator workspace");
      await page.screenshot({path: path.join(config.images, "studio-conversa.png"), fullPage: true});

      await page.getByRole("button", {name: "Planos", exact: true}).click();
      await page.getByLabel("Objetivo").fill("Calculate slope");
      await page.getByRole("button", {name: "Propor plano", exact: true}).click();
      await page.getByText("Cálculo exato", {exact: true}).waitFor();
      assert.equal(await page.getByRole("button", {name: "Executar próxima etapa"}).isDisabled(), true);
      await page.getByRole("button", {name: "Guardar plano", exact: true}).click();
      await page.getByRole("button", {name: "Executar próxima etapa"}).click();
      await page.getByText("Execução terminada. Consulte o registo.", {exact: true}).waitFor();
      await page.getByText("Valor calculado: 2", {exact: true}).waitFor();
      checks.push("reviewed plan executes exactly one real tool after authorization");
      await page.screenshot({path: path.join(config.images, "studio-planos.png"), fullPage: true});
    }
    await page.setViewportSize({width: 390, height: 844});
    await page.getByRole("button", {name: "Empréstimos", exact: true}).click();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({path: path.join(config.images, "studio-mobile.png"), fullPage: true});
    checks.push("mobile layout without horizontal overflow");
    if (config.profiles) {
      await page.getByLabel("Equipamento").selectOption("camera");
      await page.getByLabel("Responsável").fill("Registo exclusivo de Alice");
      await page.getByRole("button", {name: "Registar empréstimo"}).click();
      await page.getByText("Registo exclusivo de Alice", {exact: true}).waitFor();
      await page.getByRole("button", {name: "Sair · alice", exact: true}).click();
      await signIn("bob");
      if (config.operators) {
        assert.equal(await page.getByRole("button", {name: "Conversa", exact: true}).isVisible(), false);
        assert.equal(await page.getByRole("button", {name: "Planos", exact: true}).isVisible(), false);
        assert.equal(await page.getByRole("button", {name: "Programação", exact: true}).isVisible(), false);
        assert.equal(await page.locator("#chat-history").getByText("Mensagem privada").count(), 0);
        checks.push("restricted identity cannot see or reuse operator views");
      }
      await page.getByText("1 / 1 disponíveis", {exact: true}).waitFor();
      assert.equal(await page.getByText("Registo exclusivo de Alice", {exact: true}).count(), 0);
      checks.push("same-tab account switch isolates lending data");
      await page.getByRole("button", {name: "Memória", exact: true}).click();
      await page.getByLabel("Identificador da competência").fill(config.skill);
      await page.getByRole("button", {name: "Consultar", exact: true}).click();
      await page.getByText("O registo solicitado não está disponível.").waitFor();
      checks.push("another operator cannot read an existing private skill");
      const response = await page.request.post(config.url + "/v1/science/interpolant", {
        headers: {Authorization: "Bearer " + config.profiles.bob},
        data: {operation: "derivative", nodes: [0, 1], values: [0, 2], point: 0, order: 1}
      });
      assert.equal(response.status(), 403);
      assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
      checks.push("restricted scope rejected and credentials absent from browser storage");
    }
    assert.deepEqual(errors, []);
    checks.push("no uncaught browser errors");
    process.stdout.write(JSON.stringify({passed: true, checks, desktop: [1440, 900], mobile: [390, 844]}));
  } finally {
    await browser.close();
  }
}

test().catch(error => {
  process.stderr.write(error.stack + "\n");
  process.exitCode = 1;
});
