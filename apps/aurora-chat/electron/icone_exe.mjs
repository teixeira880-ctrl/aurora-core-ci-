import * as ResEdit from "resedit";
import * as PELibrary from "pe-library";
import fs from "fs";
const [exe, ico, ver] = process.argv.slice(2);
const pe = PELibrary.NtExecutable.from(fs.readFileSync(exe), { ignoreCert: true });
const res = PELibrary.NtExecutableResource.from(pe);
const icon = ResEdit.Data.IconFile.from(fs.readFileSync(ico));
const groups = ResEdit.Resource.IconGroupEntry.fromEntries(res.entries);
const id = groups.length ? groups[0].id : 1, lang = groups.length ? groups[0].lang : 1033;
ResEdit.Resource.IconGroupEntry.replaceIconsForResource(res.entries, id, lang, icon.icons.map(i => i.data));
const vi = ResEdit.Resource.VersionInfo.fromEntries(res.entries)[0];
if (vi) {
  const [a, b, c] = ver.split(".").map(Number);
  vi.setFileVersion(a, b, c, 0, lang); vi.setProductVersion(a, b, c, 0, lang);
  vi.setStringValues({ lang, codepage: 1200 }, { ProductName: "Aurora", FileDescription: "Aurora", CompanyName: "ConstruPilot", LegalCopyright: "ConstruPilot", OriginalFilename: "Aurora.exe" });
  vi.outputToResourceEntries(res.entries);
}
res.outputResource(pe);
fs.writeFileSync(exe, Buffer.from(pe.generate()));
console.log("ícone e versão aplicados", id, lang);
