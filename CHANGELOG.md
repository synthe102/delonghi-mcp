# Changelog

## [0.6.2](https://github.com/synthe102/delonghi-mcp/compare/v0.6.1...v0.6.2) (2027-01-01)


### Bug Fixes

* **deps:** update dependency mcp to v2.4.0 ([#87](https://github.com/synthe102/delonghi-mcp/issues/87)) ([4ac11a6](https://github.com/synthe102/delonghi-mcp/commit/4ac11a62680b0f15c4e6923691f11846a93f86c7))
* **deps:** update dependency mcp to v2.4.1 ([#89](https://github.com/synthe102/delonghi-mcp/issues/89)) ([c387fcc](https://github.com/synthe102/delonghi-mcp/commit/c387fcc1330574fe86cf72388bfeb9acdf39750e))
* **deps:** update dependency pydantic-settings to v2.16.4 ([#65](https://github.com/synthe102/delonghi-mcp/issues/65)) ([0306ab7](https://github.com/synthe102/delonghi-mcp/commit/0306ab7f1d6047aa604eaf1246a209c692883fb6))
* **deps:** update dependency pydantic-settings to v2.17.0 ([#94](https://github.com/synthe102/delonghi-mcp/issues/94)) ([41e28cd](https://github.com/synthe102/delonghi-mcp/commit/41e28cd1ce015459eaae5b875080086b309a5d75))
* **deps:** update dependency typer to v0.29.4 ([#81](https://github.com/synthe102/delonghi-mcp/issues/81)) ([ef1a9ab](https://github.com/synthe102/delonghi-mcp/commit/ef1a9abea3d76e57bbf160eba7550a9967225796))
* **deps:** update dependency typer to v0.29.5 ([#86](https://github.com/synthe102/delonghi-mcp/issues/86)) ([ea68ec1](https://github.com/synthe102/delonghi-mcp/commit/ea68ec1cda1af4c7a3719dc6918e03d9b7232aea))
* **deps:** update dependency typer to v0.30.1 ([#90](https://github.com/synthe102/delonghi-mcp/issues/90)) ([b5209e9](https://github.com/synthe102/delonghi-mcp/commit/b5209e9f8e867cc70c3ee7956210d752ee96e369))
* **deps:** update dependency typer to v0.30.3 ([#92](https://github.com/synthe102/delonghi-mcp/issues/92)) ([e708806](https://github.com/synthe102/delonghi-mcp/commit/e70880652c4c828253115d516af033a038fa16c2))

## [0.6.1](https://github.com/synthe102/delonghi-mcp/compare/v0.6.0...v0.6.1) (2026-12-01)


### Bug Fixes

* **deps:** update dependency httpx to v0.29.0 ([#46](https://github.com/synthe102/delonghi-mcp/issues/46)) ([6ba54c2](https://github.com/synthe102/delonghi-mcp/commit/6ba54c246cee50297cbe9c92ab9c15a1269c738c))
* **deps:** update dependency mcp to v1.30.0 ([#47](https://github.com/synthe102/delonghi-mcp/issues/47)) ([37a5091](https://github.com/synthe102/delonghi-mcp/commit/37a50917b39ae88e1221ba2820c53a1bef7f979e))
* **deps:** update dependency mcp to v2 ([#53](https://github.com/synthe102/delonghi-mcp/issues/53)) ([565688e](https://github.com/synthe102/delonghi-mcp/commit/565688e624455aaae0505939ae464caa4c2279f9))
* **deps:** update dependency pydantic to v2.14.4 ([#49](https://github.com/synthe102/delonghi-mcp/issues/49)) ([694d0c4](https://github.com/synthe102/delonghi-mcp/commit/694d0c4015ce1947efc05691194d031a8c5557e5))
* **deps:** update dependency pydantic-settings to v2.16.3 ([#41](https://github.com/synthe102/delonghi-mcp/issues/41)) ([59a3f3f](https://github.com/synthe102/delonghi-mcp/commit/59a3f3f3a9f714cbb3dd977be1f59527f0490798))
* **deps:** update dependency typer to v0.29.3 ([#42](https://github.com/synthe102/delonghi-mcp/issues/42)) ([0eb60cf](https://github.com/synthe102/delonghi-mcp/commit/0eb60cf7975cb9f23dd6e71e6213f3b6f35a756b))
* resolve ty 1.0 and ruff 0.17 check failures ([#51](https://github.com/synthe102/delonghi-mcp/issues/51)) ([6da8182](https://github.com/synthe102/delonghi-mcp/commit/6da81820dacd8a6395bfc5a2a157610a293b478a))

## [0.6.0](https://github.com/synthe102/delonghi-mcp/compare/v0.5.0...v0.6.0) (2026-04-19)


### Features

* add --json output mode to the CLI ([18fe7eb](https://github.com/synthe102/delonghi-mcp/commit/18fe7eb9fbc34c8004121caa2a6e3635f3779b15))
* add delonghi CLI alongside the MCP server ([1aca417](https://github.com/synthe102/delonghi-mcp/commit/1aca4177302c8583abae4e42f17973be6c47ec12))


### Bug Fixes

* **cli:** narrow _run coro param from Awaitable to Coroutine ([122ea5e](https://github.com/synthe102/delonghi-mcp/commit/122ea5ec8d2658299b393c775ec8edcf12bea889))

## [0.5.0](https://github.com/synthe102/delonghi-mcp/compare/v0.4.0...v0.5.0) (2026-04-19)


### Features

* bake in Ayla app credentials as defaults ([a5c4b34](https://github.com/synthe102/delonghi-mcp/commit/a5c4b349a0e155d6b7c6702ff4f5f0bf8a5f1a13))


### Documentation

* update protocol.md with TV pair encoding, power-on command, and extended recipe IDs ([5d58dc3](https://github.com/synthe102/delonghi-mcp/commit/5d58dc3382526be55c0beb3d90da9fb539afb562))

## [0.4.0](https://github.com/synthe102/delonghi-mcp/compare/v0.3.1...v0.4.0) (2026-04-05)


### Features

* add quantity and intensity customization to brew_coffee ([#14](https://github.com/synthe102/delonghi-mcp/issues/14)) ([971901d](https://github.com/synthe102/delonghi-mcp/commit/971901d829688519038fa4cb107727e347354e65))

## [0.3.1](https://github.com/synthe102/delonghi-mcp/compare/v0.3.0...v0.3.1) (2026-04-05)


### Bug Fixes

* run connection handshake before power_on command ([#11](https://github.com/synthe102/delonghi-mcp/issues/11)) ([63e8503](https://github.com/synthe102/delonghi-mcp/commit/63e8503106e71b384e4ff67d2251cdc48bdf4522))

## [0.3.0](https://github.com/synthe102/delonghi-mcp/compare/v0.2.0...v0.3.0) (2026-04-05)


### Features

* add email/password auth via Gigya SSO ([#9](https://github.com/synthe102/delonghi-mcp/issues/9)) ([1273a47](https://github.com/synthe102/delonghi-mcp/commit/1273a4761e40e05febe1a7e7f20bcadee7420f0d))

## [0.2.0](https://github.com/synthe102/delonghi-mcp/compare/v0.1.0...v0.2.0) (2026-04-05)


### Features

* remove email/password auth, add integration tests ([a96d6bc](https://github.com/synthe102/delonghi-mcp/commit/a96d6bc2b814c4a450bd05263eb121af59406eb8))


### Documentation

* remove LLM hallucinations ([f6117d6](https://github.com/synthe102/delonghi-mcp/commit/f6117d69a895b4d2b990f291cf4a00ad8dcf01ef))

## 0.1.0 (2026-04-05)


### Documentation

* claude -&gt; agents ([4ead369](https://github.com/synthe102/delonghi-mcp/commit/4ead369eec765eb35387a3772ea78bf77d8fd478))
