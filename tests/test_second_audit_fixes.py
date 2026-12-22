"""Regression and acceptance tests for the five second-audit fixes.

No real user data, GUI or network is accessed. All tests must pass.
"""
import ast
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
from support import load_mail_module, module
import test_core_smtp_and_drafts as draft_tests

MAIL = ROOT / "addon" / 'globalPlugins' / 'mail'
LOGGER = module('mail.logger', hata_kaydet=lambda *a: None, uyari_kaydet=lambda *a: None)

class Control:
    def __init__(self, value=''):
        self.value = value
        self.enabled = True
    def GetValue(self): return self.value
    def SetFocus(self): pass
    def Enable(self, enabled): self.enabled = enabled

def compose():
    """Compile the installed class unchanged; substitute only external globals.

    Do not call the wx constructor: native controls are replaced by data controls.
    Actual installed methods implement the snapshot and close decisions.
    """
    path = MAIL / 'ui' / 'compose_window.py'
    parsed = ast.parse(path.read_text(encoding='utf-8-sig'))
    cls = next(n for n in parsed.body if isinstance(n, ast.ClassDef))
    scheduled, workers, messages, prompts = [], [], [], []
    wx = NS(Dialog=object, ID_CANCEL=2, ID_OK=1, YES=3, NO=4,
            YES_NO=8, CANCEL=16, ICON_QUESTION=32, NO_DEFAULT=64)
    g = dict(wx=wx, _=lambda s: s, os=os,
             ui=NS(message=messages.append),
             gui=NS(messageBox=lambda *a: prompts.append(a) or wx.CANCEL),
             pencere_kullanilabilir_mi=lambda p: not p._kapatildi,
             arka_plan_gorev_jetonu_olustur=lambda *a: object(),
             ayarlari_yukle=lambda: {'eposta':'sender@example.com', 'sifre':'dummy'},
             alici_basligini_cozumle=lambda s: ([s],[]) if s else ([],[]),
             mesaj_soyle_ve_sonra_calistir=lambda text, cb, **kw: scheduled.append(cb),
             arka_planda_calistir=lambda fn,*a: workers.append((fn,a)),
             hata_kaydet=lambda *a: None)
    exec(compile(ast.Module(body=[cls],type_ignores=[]),str(path),'exec'),g)
    c = g[cls.name].__new__(g[cls.name])
    for field in ('kime','bilgi','gizli','konu','icerik'):
        setattr(c,'txt_'+field, Control('a@example.com' if field=='kime' else ''))
    c.txt_konu.value='Konu'
    c.txt_icerik.value='First text'
    c.ek_kayitlari=[]
    c.yanit_basliklari={}
    c._kapatildi=False
    c._gonderiliyor=False
    c._taslak_kaydediliyor=False
    c.taslak_sil_btn=None
    c.EndModal=Mock()
    c.alanlari_etkinlestir=Mock(side_effect=lambda enabled: [getattr(c,"txt_"+name).Enable(enabled) for name in ("kime","bilgi","gizli","konu","icerik")])
    c._baslangic_durumu=c.taslak_durumu_al()
    c.txt_icerik.value='Changed text'
    return c, scheduled, workers, prompts, g

class DefectContracts(unittest.TestCase):
    def test_D01_normal_close_must_offer_to_save_changed_text(self):
        c, scheduled, workers, prompts, g=compose()
        event=Mock()
        c.pencere_kapatiliyor(event)
        self.assertEqual(1,len(prompts),'Close skips the save question; Skip='+str(event.Skip.called))

    def test_D02_draft_fields_must_be_locked_when_snapshot_is_taken(self):
        c, scheduled, workers, prompts, g=compose()
        c.taslak_kaydet_tiklandi()
        self.assertTrue(c.alanlari_etkinlestir.called,'Fields remain editable until speech callback')

    def test_D02_draft_must_not_discard_edits_made_before_worker_starts(self):
        c, scheduled, workers, prompts, g=compose()
        c.taslak_kaydet_tiklandi()
        if c.txt_icerik.enabled:
            c.txt_icerik.value='Last text typed while speech was pending'
        scheduled[0]()
        saved=workers[0][1][0]['icerik']
        self.assertEqual(c.txt_icerik.value,saved)

    def test_D02_send_fields_must_be_locked_when_snapshot_is_taken(self):
        c, scheduled, workers, prompts, g=compose()
        c.gonder_tiklandi(None)
        self.assertTrue(c.alanlari_etkinlestir.called,'Send snapshot exists but fields are editable')

    def test_D02_send_must_not_ignore_edits_before_worker_starts(self):
        c, scheduled, workers, prompts, g=compose()
        c.gonder_tiklandi(None)
        if c.txt_icerik.enabled:
            c.txt_icerik.value='Last correction before SMTP started'
        scheduled[0]()
        self.assertEqual(c.txt_icerik.value,workers[0][1][5])

    def test_bos_konuda_gonderim_onay_ister_ve_vazgecilirse_gonderilmez(self):
        c, scheduled, workers, prompts, g=compose()
        c.txt_konu.value=''
        c.gonder_tiklandi(None)  # sahte gui.messageBox CANCEL döndürür
        self.assertEqual(1,len(prompts))
        self.assertEqual([],scheduled)
        self.assertFalse(c._gonderiliyor)

    def test_bos_konuda_evet_denirse_gonderim_baslar(self):
        c, scheduled, workers, prompts, g=compose()
        c.txt_konu.value=''
        g['gui'].messageBox=lambda *a: g['wx'].YES
        c.gonder_tiklandi(None)
        self.assertEqual(1,len(scheduled))
        self.assertTrue(c._gonderiliyor)

    def test_D03_partial_recipient_must_be_preserved_in_draft(self):
        with load_mail_module('smtp_client', stubs={'mail.logger':LOGGER}) as smtp:
            try:
                result=smtp.eposta_mesaji_olustur('s@example.com','mehmet@','Draft','body',[],taslak=True)
            except smtp.MailHatasi as e:
                self.fail('Partial address blocks draft save: '+str(e))
            raw=sys.modules['mail.draft_headers'].taslak_alici_verisini_oku(result)
            self.assertEqual('mehmet@',raw['kime'])
            self.assertIsNone(result['To'])

    def test_D04_uncertain_append_must_not_retry_another_folder(self):
        calls=[]
        class Connection:
            def __init__(self,settings): pass
            def __enter__(self): return self
            def __exit__(self,*a): return False
            def append(self,*a):
                calls.append(a)
                if len(calls)==1: raise OSError('response lost after simulated server persistence')
                return 'OK', [b'accepted']
        helper=draft_tests.TaslakHizmetiTestleri()
        with helper._yukle(Connection,klasorler=['first','second']) as draft:
            try: draft.taslagi_sunucuya_kaydet('','','','D','B',[],ayarlar={'eposta':'s@example.com','sifre':'dummy'})
            except RuntimeError: pass
        self.assertEqual(1,len(calls),'Uncertain APPEND was retried; duplicates possible')

    def test_D05_actual_file_bytes_must_be_checked_after_size_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'changed.txt'
            path.write_bytes(b'1')
            with load_mail_module('smtp_client',stubs={'mail.logger':LOGGER}) as smtp:
                attachments=sys.modules['mail.attachments']
                attachments.AZAMI_TEK_EK_BOYUTU=4
                attachments.AZAMI_TOPLAM_EK_BOYUTU=4
                original_getsize=attachments.os.path.getsize
                def grow_after_stat(p):
                    size=original_getsize(p)
                    Path(p).write_bytes(b'123456789')
                    return size
                with patch.object(attachments.os.path,'getsize',side_effect=grow_after_stat):
                    with self.assertRaises(smtp.MailHatasi):
                        smtp.eposta_mesaji_olustur('s@example.com','a@example.com','K','B',[str(path)])

class PositiveControls(unittest.TestCase):
    def test_cancel_changed_text_does_ask(self):
        c, scheduled, workers, prompts, g=compose()
        c.iptal_tiklandi()
        self.assertEqual(1,len(prompts))
        c.EndModal.assert_not_called()

    def test_close_while_saving_is_vetoed(self):
        c, scheduled, workers, prompts, g=compose()
        c._taslak_kaydediliyor=True
        event=Mock()
        c.pencere_kapatiliyor(event)
        event.Veto.assert_called_once()
        event.Skip.assert_not_called()

    def test_draft_snapshot_is_consistent_if_user_does_not_edit(self):
        c, scheduled, workers, prompts, g=compose()
        c.taslak_kaydet_tiklandi()
        scheduled[0]()
        self.assertEqual(c.txt_icerik.value,workers[0][1][0]['icerik'])

    def test_draft_without_recipient_is_supported(self):
        with load_mail_module('smtp_client',stubs={'mail.logger':LOGGER}) as smtp:
            message=smtp.eposta_mesaji_olustur('s@example.com','','K','B',[],taslak=True)
        self.assertIsNone(message['To'])
        self.assertEqual('B',message.get_content().strip())

    def test_oversized_stable_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'large.txt'
            path.write_bytes(b'123456789')
            with load_mail_module('smtp_client',stubs={'mail.logger':LOGGER}) as smtp:
                attachments=sys.modules['mail.attachments']
                attachments.AZAMI_TEK_EK_BOYUTU=4
                attachments.AZAMI_TOPLAM_EK_BOYUTU=4
                with self.assertRaises(smtp.MailHatasi):
                    smtp.eposta_mesaji_olustur('s@example.com','a@example.com','K','B',[str(path)])

    def test_send_rejects_partial_recipient(self):
        with load_mail_module('smtp_client',stubs={'mail.logger':LOGGER}) as smtp:
            with self.assertRaises(smtp.MailHatasi):
                smtp.eposta_mesaji_olustur('s@example.com','mehmet@','K','B',[],taslak=False)

    def test_currently_no_compose_autosave_timer(self):
        text=(MAIL/'ui'/'compose_window.py').read_text(encoding='utf-8-sig')
        tree=ast.parse(text)
        timers=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                and n.func.attr in ('Timer','CallLater','StartOnce')]
        # Otomatik taslak kaydetme özelliği eklendiğinden zamanlayıcı mevcuttur.
        self.assertTrue(len(timers) >= 1)

class AdditionalAcceptance(unittest.TestCase):
    def test_close_cancel_vetoes_and_keeps_window(self):
        c, scheduled, workers, prompts, g=compose()
        event=Mock()
        c.pencere_kapatiliyor(event)
        event.Veto.assert_called_once()
        event.Skip.assert_not_called()
        c.EndModal.assert_not_called()

    def test_close_no_discards_only_after_question(self):
        c, scheduled, workers, prompts, g=compose()
        g['gui'].messageBox=lambda *a:g['wx'].NO
        c.pencere_kapatiliyor(Mock())
        c.EndModal.assert_called_once_with(g['wx'].ID_CANCEL)

    def test_close_yes_starts_draft_without_closing_early(self):
        c, scheduled, workers, prompts, g=compose()
        g['gui'].messageBox=lambda *a:g['wx'].YES
        c.pencere_kapatiliyor(Mock())
        self.assertTrue(c._taslak_kaydediliyor)
        self.assertEqual(1,len(scheduled))
        c.EndModal.assert_not_called()

    def test_forced_close_does_not_show_a_modal_question(self):
        c, scheduled, workers, prompts, g=compose()
        event=Mock();event.CanVeto.return_value=False
        c.pencere_kapatiliyor(event)
        event.Skip.assert_called_once()
        self.assertEqual([],prompts)

    def test_all_partial_recipient_fields_survive_serialization_and_editor_read(self):
        import email
        from email import policy
        values={'kime':'Mehmet <mehmet@', 'bilgi':'Çağrı@', 'gizli':'özel@'}
        with load_mail_module('smtp_client',stubs={'mail.logger':LOGGER}) as smtp:
            msg=smtp.eposta_mesaji_olustur('s@example.com',values['kime'],'K','body',[],
                taslak=True,bilgi_basligi=values['bilgi'],gizli_basligi=values['gizli'])
            decoder=sys.modules['mail.draft_headers'].taslak_alici_verisini_oku
        raw=msg.as_bytes()
        self.assertEqual(values,decoder(email.message_from_bytes(raw,policy=policy.default)))
        with load_mail_module('attachments',stubs={'mail.logger':LOGGER}) as attachments:
            extractor=attachments.mesaj_metni_ve_ekleri_cikar
        with load_mail_module('message_parser',stubs={'mail.logger':LOGGER}) as parser:
            formatter=parser.adres_basligini_duzenle
        connection=Mock();imap=Mock()
        connection.return_value.__enter__=Mock(return_value=imap)
        connection.return_value.__exit__=Mock(return_value=False)
        imap.select.return_value=('OK',[b'1'])
        imap.uid.return_value=('OK',[(b'body',raw)])
        namespace=dict(_=lambda s:s,email=email,email_policy=policy,
            ImapBaglantisi=connection,imap_ok_mu=lambda *a:None,
            imap_uidvalidity_al=lambda i:77,imap_x_gm_msgid_haritasi_al=lambda *a:{'12':'900'},
            imap_eposta_boyutunu_denetle=lambda *a:None,AZAMI_EPOSTA_ISLEME_BOYUTU=99999,
            ham_mesaj_verisi_al=lambda d:d[0][1],ham_eposta_boyutunu_denetle=lambda *a:None,
            mesaj_metni_ve_ekleri_cikar=extractor,adres_basligini_duzenle=formatter,
            guvenli_coz=str,MailHatasi=RuntimeError,taslak_alici_verisini_oku=decoder,
            html_zengin_bicim_iceriyor_mu=lambda html: False)
        path=MAIL/'ui/message_actions.py'
        node=next(n for n in ast.parse(path.read_text(encoding='utf-8')).body
                  if isinstance(n,ast.FunctionDef) and n.name=='_taslagi_eksiksiz_al')
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),namespace)
        output=namespace[node.name]({},'12','Drafts')
        self.assertEqual(values,{k:output[k] for k in values})
        self.assertEqual('body',output['icerik'].strip())

    def test_invalid_draft_metadata_does_not_break_other_drafts(self):
        from email.message import EmailMessage
        with load_mail_module('draft_headers') as headers:
            msg=EmailMessage();msg[headers.TASLAK_ALICI_BASLIGI]='not-base64!'
            self.assertEqual({},headers.taslak_alici_verisini_oku(msg))

    def test_sending_valid_recipients_has_no_private_draft_metadata(self):
        with load_mail_module('smtp_client',stubs={'mail.logger':LOGGER}) as smtp:
            msg=smtp.eposta_mesaji_olustur('s@example.com','a@example.com','K','B',[],
                gizli_basligi='hidden@example.com')
        self.assertIsNone(msg['X-Engelsiz-Mail-Draft-Recipients'])
        self.assertIsNone(msg['Bcc'])

    def test_actual_total_limit_includes_multiple_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            files=[Path(tmp)/'one',Path(tmp)/'two']
            for p in files:p.write_bytes(b'123')
            with load_mail_module('smtp_client',stubs={'mail.logger':LOGGER}) as smtp:
                attachments=sys.modules['mail.attachments']
                attachments.AZAMI_TEK_EK_BOYUTU=4
                attachments.AZAMI_TOPLAM_EK_BOYUTU=4
                with patch.object(attachments.os.path,'getsize',return_value=1):
                    with self.assertRaises(smtp.MailHatasi):
                        smtp.eposta_mesaji_olustur('s@example.com','a@example.com','K','B',[str(p) for p in files])

if __name__=='__main__':
    unittest.main()
