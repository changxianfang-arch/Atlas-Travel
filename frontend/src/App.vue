<template>
  <a-config-provider
    :theme="{ token: { colorPrimary: '#126558', borderRadius: 9 } }"
  >
    <header class="mast">
      <div>
        <router-link to="/"><b>↗</b> 途序 <small>ATLAS</small></router-link>
        <span
          >私人行程工作台　 /　
          <a href="/docs" target="_blank">API 文档 ↗</a></span
        >
      </div>
    </header>
    <router-view />
    <footer>途序 ATLAS　·　基于 Datawhale Hello-Agents 第十三章二次开发</footer>
  </a-config-provider>
</template>
<style>
body {
  margin: 0;
  background: #f5f5ef;
  color: #183c36;
  font-family: "Microsoft YaHei", sans-serif;
}
.mast {
  border-bottom: 1px solid #d8e0da;
  background: #fff;
}
.mast > div {
  max-width: 1176px;
  margin: auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 18px 24px;
  font-size: 13px;
}
.mast a {
  text-decoration: none;
  color: #144d45;
}
.mast div > a {
  font-weight: bold;
  font-size: 21px;
}
.mast b {
  background: #166559;
  color: white;
  border-radius: 50%;
  display: inline-grid;
  place-items: center;
  width: 35px;
  height: 35px;
}
.mast small {
  letter-spacing: 3px;
  font-size: 12px;
}
footer {
  text-align: center;
  padding: 30px;
  color: #536b65;
  font-size: 12px;
}
@media (max-width: 600px) {
  .mast span {
    font-size: 0;
  }
  .mast span a {
    font-size: 12px;
  }
}
</style>
