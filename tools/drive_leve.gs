/**
 * Cópias leves de uma pasta do Google Drive, para o Claude etiquetar pelo chat.
 *
 * O conector do Drive no Claude só baixa arquivos de até 10 MB. Este script pede ao
 * próprio Drive uma versão reduzida de cada foto (inclusive RAW, como .NEF) e salva
 * em "Meu Drive/autoreels-leve/<nome da pasta>/...", com as mesmas subpastas.
 * Os originais não são alterados nem baixados.
 *
 * Como usar:
 *   1. Abra https://script.google.com, crie um projeto e cole este arquivo.
 *   2. Troque ORIGEM pelo ID da pasta (o trecho depois de /folders/ no link dela).
 *   3. Selecione a função gerarCopiasLeves e clique em Executar. Na primeira vez o
 *      Google pede permissão para acessar o Drive.
 *   4. O Apps Script para cada execução em 6 minutos. Se o registro disser
 *      "Rode de novo", clique em Executar outra vez: ele pula o que já foi feito.
 *
 * Nome das cópias: foto.jpg -> foto.jpg; DSC_0001.NEF -> DSC_0001.NEF.jpg
 * (tirando o ".jpg" do fim volta o nome original).
 */

const ORIGEM = 'COLE_AQUI_O_ID_DA_PASTA';
const LADO = 2560;               // lado maior da cópia, em pixels
const DESTINO_RAIZ = 'autoreels-leve';
const LIMITE_MS = 5 * 60 * 1000; // para antes do corte de 6 min do Apps Script

function gerarCopiasLeves() {
  const t0 = Date.now();
  const origem = DriveApp.getFolderById(ORIGEM);
  const destino = pasta_(pasta_(DriveApp.getRootFolder(), DESTINO_RAIZ), origem.getName());
  const s = { feitas: 0, jaExistiam: 0, falhas: [], ignorados: 0, faltam: 0, porPasta: {} };
  percorrer_(origem, destino, origem.getName(), s, t0);

  Object.keys(s.porPasta).sort().forEach(function (p) {
    Logger.log(p + ': ' + s.porPasta[p] + ' fotos');
  });
  Logger.log('Cópias novas: ' + s.feitas + ' | já existiam: ' + s.jaExistiam +
             ' | não são fotos (ignorados): ' + s.ignorados + ' | falhas: ' + s.falhas.length);
  s.falhas.forEach(function (f) { Logger.log('  falhou: ' + f); });
  Logger.log(s.faltam ? 'Faltam ' + s.faltam + ' fotos. Rode de novo.' : 'Pronto: tudo copiado em ' +
             DESTINO_RAIZ + '/' + origem.getName());
}

function percorrer_(origem, destino, caminho, s, t0) {
  const existentes = {};
  const it0 = destino.getFiles();
  while (it0.hasNext()) existentes[it0.next().getName()] = true;

  const arquivos = origem.getFiles();
  while (arquivos.hasNext()) {
    const f = arquivos.next();
    if (f.getMimeType().indexOf('image/') !== 0) { s.ignorados++; continue; }
    s.porPasta[caminho] = (s.porPasta[caminho] || 0) + 1;
    const nome = /\.jpe?g$/i.test(f.getName()) ? f.getName() : f.getName() + '.jpg';
    if (existentes[nome]) { s.jaExistiam++; continue; }
    if (Date.now() - t0 > LIMITE_MS) { s.faltam++; continue; }
    try {
      destino.createFile(miniatura_(f.getId()).setName(nome));
      s.feitas++;
    } catch (e) {
      s.falhas.push(caminho + '/' + f.getName() + ' (' + e.message + ')');
    }
  }
  const sub = origem.getFolders();
  while (sub.hasNext()) {
    const o = sub.next();
    percorrer_(o, pasta_(destino, o.getName()), caminho + '/' + o.getName(), s, t0);
  }
}

function miniatura_(id) {
  const auth = { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() }, muteHttpExceptions: true };
  const meta = UrlFetchApp.fetch('https://www.googleapis.com/drive/v3/files/' + id +
                                 '?fields=thumbnailLink&supportsAllDrives=true', auth);
  if (meta.getResponseCode() !== 200) throw new Error('metadados: HTTP ' + meta.getResponseCode());
  const link = JSON.parse(meta.getContentText()).thumbnailLink;
  if (!link) throw new Error('o Drive ainda não gerou prévia deste arquivo');
  const r = UrlFetchApp.fetch(link.replace(/=s\d+$/, '') + '=s' + LADO, auth);
  if (r.getResponseCode() !== 200) throw new Error('prévia: HTTP ' + r.getResponseCode());
  return r.getBlob().setContentType('image/jpeg');
}

function pasta_(pai, nome) {
  const it = pai.getFoldersByName(nome);
  return it.hasNext() ? it.next() : pai.createFolder(nome);
}
