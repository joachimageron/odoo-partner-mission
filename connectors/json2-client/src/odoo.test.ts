import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import http from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, describe, it } from 'node:test';

import { CleApi, ErreurOdoo, OdooClient } from './odoo.ts';

interface ReqCapture {
  url: string;
  auth: string | undefined;
  db: string | string[] | undefined;
  body: Record<string, unknown>;
}

describe('OdooClient & CleApi (/json/2/)', () => {
  let server: http.Server;
  let baseUrl: string;
  let lastReq: ReqCapture | null = null;
  let handler: (req: ReqCapture) => { status: number; body: unknown };

  before(async () => {
    server = http.createServer((req, res) => {
      let raw = '';
      req.on('data', (chunk) => {
        raw += chunk;
      });
      req.on('end', () => {
        lastReq = {
          url: req.url ?? '',
          auth: req.headers.authorization,
          db: req.headers['x-odoo-database'],
          body: raw ? (JSON.parse(raw) as Record<string, unknown>) : {},
        };
        const out = handler(lastReq);
        res.writeHead(out.status, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(out.body));
      });
    });

    await new Promise<void>((resolve) => {
      server.listen(0, '127.0.0.1', () => resolve());
    });
    const addr = server.address();
    assert.ok(addr && typeof addr === 'object');
    baseUrl = `http://127.0.0.1:${addr.port}`;
  });

  after(async () => {
    await new Promise<void>((resolve, reject) => {
      server.close((err) => (err ? reject(err) : resolve()));
    });
  });

  it('envoie les en-têtes Bearer et X-Odoo-Database sur searchRead', async () => {
    handler = () => ({
      status: 200,
      body: [{ id: 1, name: 'MIS/2026/0001', title: 'Connecteur API' }],
    });

    const odoo = new OdooClient(`${baseUrl}/`, 'secret-key', 'prod_db');
    const rows = await odoo.searchRead<{ id: number; name: string }>(
      'partner.mission',
      [['state', '=', 'in_progress']],
      ['name', 'title'],
    );

    assert.equal(rows.length, 1);
    assert.equal(rows[0].name, 'MIS/2026/0001');
    assert.equal(lastReq?.url, '/json/2/partner.mission/search_read');
    assert.equal(lastReq?.auth, 'bearer secret-key');
    assert.equal(lastReq?.db, 'prod_db');
  });

  it('crée un enregistrement avec mail_create_nosubscribe', async () => {
    handler = () => ({ status: 200, body: [42] });

    const odoo = new OdooClient(baseUrl, 'secret-key');
    const id = await odoo.creer('partner.mission', { title: 'Migration v19' });

    assert.equal(id, 42);
    assert.equal(lastReq?.url, '/json/2/partner.mission/create');
    assert.deepEqual(lastReq?.body.context, { mail_create_nosubscribe: true });
  });

  it('lève une ErreurOdoo typée sur erreur HTTP JSON', async () => {
    handler = () => ({
      status: 403,
      body: { name: 'odoo.exceptions.AccessError', message: 'Accès refusé' },
    });

    const odoo = new OdooClient(baseUrl, 'bad-key');
    await assert.rejects(
      () => odoo.searchRead('partner.mission', [], ['name']),
      (err: unknown) => {
        assert.ok(err instanceof ErreurOdoo);
        assert.equal(err.statut, 403);
        assert.equal(err.nom, 'odoo.exceptions.AccessError');
        assert.match(err.message, /Accès refusé/);
        return true;
      },
    );
  });

  it('renouvelle la clé API après 30 jours puis révoque l ancienne', async () => {
    const dir = await mkdtemp(join(tmpdir(), 'odoo-key-'));
    const fichier = join(dir, 'cle.json');
    const appels: string[] = [];

    try {
      handler = (req) => {
        appels.push(`${req.url}|${req.auth}`);
        if (req.url.endsWith('/generate')) {
          return { status: 200, body: 'nouvelle_cle_api_super_longue_123456' };
        }
        return { status: 200, body: true };
      };

      const logs: string[] = [];
      const cleApi = new CleApi(fichier, 'ancienne_cle_initiale_123456', (m) => logs.push(m));
      const etatInitial = await cleApi.actuelle();
      const odoo = new OdooClient(baseUrl, etatInitial.cle);

      // À J+10 : pas de rotation
      const j10 = new Date(Date.parse(etatInitial.depuis) + 10 * 86_400_000);
      assert.equal(await cleApi.renouvelerSiBesoin(odoo, j10), false);
      assert.equal(appels.length, 0);

      // À J+31 : génération + sauvegarde + révocation avec la nouvelle clé
      const j31 = new Date(Date.parse(etatInitial.depuis) + 31 * 86_400_000);
      assert.equal(await cleApi.renouvelerSiBesoin(odoo, j31), true);
      assert.deepEqual(appels, [
        '/json/2/res.users.apikeys/generate|bearer ancienne_cle_initiale_123456',
        '/json/2/res.users.apikeys/revoke|bearer nouvelle_cle_api_super_longue_123456',
      ]);

      const sauvee = JSON.parse(await readFile(fichier, 'utf8')) as { cle: string };
      assert.equal(sauvee.cle, 'nouvelle_cle_api_super_longue_123456');
      assert.ok(logs.some((l) => l.includes('renouvelée')));
    } finally {
      await rm(dir, { recursive: true, force: true });
    }
  });
});
