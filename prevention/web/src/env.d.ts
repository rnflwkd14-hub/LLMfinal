/// <reference types="vite/client" />
declare module "virtual:art-list" {
  /** public/art 아래 있는 그림 ("<편>/<id>", 확장자 없이) */
  const list: string[];
  export default list;
}
