# Third-party notices

## DeepSeek Harness and Cordis

Modus uses [Cordis](https://github.com/cordiverse/cordis) for dependency injection,
plugin registration, events and disposal. The harness imports `cordis` from the
DeepSeek distribution [@deepseek-ai/cordis](https://github.com/deepseek-ai/deepseek-harness/tree/master/vendor/cordis)
4.2.1 and uses its [@deepseek-ai/cosmokit](https://github.com/deepseek-ai/deepseek-harness/tree/master/vendor/cosmokit)
1.10.1 dependency. Both are distributed under the MIT license below.
The [offline packages](packages/harness-core/vendor) contain the original runtime,
source and license files from DeepSeek Harness with TypeScript declarations
regenerated from those sources.

DeepSeek Harness is copyright (c) 2026 DeepSeek and distributed under the
[MIT License](https://github.com/deepseek-ai/deepseek-harness/blob/master/LICENSE).

### Cordis and Cosmokit MIT license

Copyright (c) 2021-present Shigma

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## MathAgent Modeling Kit

The embedded [MathAgent Modeling Kit](packages/mathagent-kit/README.md) is
copyright (c) 2026 Wu Yanqiao. Its [MIT license](packages/mathagent-kit/LICENSE)
is included with the source and standalone ZIP. The embedded copy shares
identical LaTeX template fonts and restores them during workspace creation.
The ZIP retains the original template layout.

Vendored software, fonts, templates and other assets retain their own notices
and terms. See the files distributed alongside them in the kit.
