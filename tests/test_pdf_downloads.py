from types import SimpleNamespace
import unittest

from pdf_downloads import final_pdf_filename


class PdfDownloadNameTest(unittest.TestCase):
    def test_form_codes_and_complete_names(self):
        for code,name,expected in [
            ('I-589-20260728','Karel Gonzalez Duardo','i589_Karel_Gonzalez_Duardo.pdf'),
            ('I-485-CAA-20260918','Jose Manuel Carrillo Fernandez','i485_Jose_Manuel_Carrillo_Fernandez.pdf'),
            ('N-400','Ana Maria De La Cruz','n400_Ana_Maria_De_La_Cruz.pdf'),
            ('I-765','  Ana   Maria  Perez  ','i765_Ana_Maria_Perez.pdf'),
        ]:
            with self.subTest(code=code):
                case=SimpleNamespace(case_type=code,client=SimpleNamespace(full_name=name))
                self.assertEqual(final_pdf_filename(case),expected)

    def test_filename_is_safe(self):
        case=SimpleNamespace(case_type='I-589-20260728',client=SimpleNamespace(full_name='Jose / Perez\\Test\r\n'))
        name=final_pdf_filename(case)
        self.assertNotIn('/',name)
        self.assertNotIn('\\',name)
        self.assertNotIn('\n',name)
        self.assertRegex(name,r'^i589_Jose_.*\.pdf$')
