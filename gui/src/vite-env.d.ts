declare module "virtual:copy" {
  import type { Copy } from "./copy/parse";
  const copy: Copy;
  export default copy;
}
