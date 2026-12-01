import unittest
import tempfile
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from scan_fixture import scan_image
from PIL import Image
from algeria_civil_records.transcribe import prompt_input, model_parameters, inference_image, full_scans, template_parameters, resolve_spec, download_space_check
from algeria_civil_records.local_models import compatible_config, check_conversion_space
from algeria_civil_records.utils import digest, write_jsonl
from algeria_civil_records.utils import settings
from algeria_civil_records.cli import selected_models

class PromptTests(unittest.TestCase):
    def test_default_runs_only_baseline_and_explicit_experiments_still_work(self):
        cfg=settings()
        self.assertEqual(selected_models(cfg),['churro-8bit'])
        self.assertEqual(selected_models(cfg,['teklia-8bit']),['teklia-8bit'])
        with self.assertRaises(ValueError):
            selected_models(cfg,['missing-model'])

    def test_ocria_uses_checkpoint_prompt_and_disables_thinking(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary)
            (folder/'prompt.txt').write_text('Official test system prompt.\n')
            spec=resolve_spec(settings()['models']['ocria-4bit'],folder)
            self.assertEqual(prompt_input(spec)[0]['content'],'Official test system prompt.\n')
            self.assertEqual(prompt_input(spec)[1]['content'],[{'type':'image'}])
            self.assertEqual(template_parameters(spec),{'enable_thinking':False})

    def test_ocria_stops_before_download_if_disk_is_full(self):
        with tempfile.TemporaryDirectory() as temporary:
            cfg=settings();cfg['data']=temporary;cfg['records']=str(Path(temporary)/'registers')
            with patch('algeria_civil_records.transcribe.shutil.disk_usage',return_value=SimpleNamespace(free=3*1024**3)):
                with self.assertRaisesRegex(RuntimeError,'before downloading'):
                    download_space_check(cfg,cfg['models']['ocria-4bit'])

    def test_churro_bf16_uses_unquantized_checkpoint_with_same_recipe(self):
        models=settings()['models']
        spec=models['churro-bf16']
        self.assertFalse(spec.get('quantize_bits'))
        self.assertEqual(spec['weight_precision'],'bf16')
        for key in ('repo','revision','system_prompt','prompt','output_format','max_tokens','min_pixels','max_pixels'):
            self.assertEqual(spec[key],models['churro-8bit'][key])

    def test_churro8_changes_precision_and_keeps_input_recipe(self):
        models=settings()['models']
        self.assertEqual(models['churro-8bit']['quantize_bits'],8)
        self.assertEqual(models['churro-4bit']['quantize_bits'],4)
        for key in ('repo','system_prompt','prompt','output_format','max_tokens','min_pixels','max_pixels'):
            self.assertEqual(models['churro-8bit'][key],models['churro-4bit'][key])

    def test_disk_space_guard_rejects_before_conversion(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary)
            (folder/'model.safetensors').write_bytes(b'x'*100)
            with patch('algeria_civil_records.local_models.shutil.disk_usage',return_value=SimpleNamespace(free=1024)):
                with self.assertRaisesRegex(OSError,'Not enough free disk space'):
                    check_conversion_space(folder,folder)
            with patch('algeria_civil_records.local_models.shutil.disk_usage',return_value=SimpleNamespace(free=20*1024**3)):
                check_conversion_space(folder,folder)

    def test_full_scan_uses_original_and_preserves_page_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary)
            image=folder/'original.jpg'
            scan_image((2400,1600)).save(image)
            write_jsonl(folder/'acquired.jsonl',[{'image_id':'scan','path':str(image),'sha256':digest(image)}])
            (folder/'pages.jsonl').write_text('original page manifest')
            scans=full_scans(folder)
            self.assertEqual(scans[0]['path'],str(image))
            self.assertEqual(scans[0]['crop_box'],[0,0,2400,1600])
            self.assertEqual((folder/'pages.jsonl').read_text(),'original page manifest')

    def test_original_models_keep_their_prompt(self):
        cfg = settings()
        for key in ('lightonocr-4bit', 'qwen3-vl-4b-4bit'):
            spec = cfg['models'][key]
            self.assertEqual(prompt_input(spec), spec['prompt'])
            self.assertEqual(model_parameters(spec), {})

    def test_churro_uses_system_and_image_only_user_turn(self):
        spec = settings()['models']['churro-4bit']
        messages = prompt_input(spec)
        self.assertEqual(messages[0]['role'], 'system')
        self.assertEqual(messages[0]['content'], spec['system_prompt'])
        self.assertEqual(messages[1], {'role':'user', 'content':[{'type':'image'}]})
        self.assertEqual(model_parameters(spec), {'min_pixels':401408, 'max_pixels':4014080})

    def test_nested_qwen_config_preserves_architecture(self):
        original = {'model_type':'qwen2_5_vl','tie_word_embeddings':False,
                    'text_config':{'model_type':'qwen2_5_vl_text','hidden_size':3584,
                                   'rope_parameters':{'rope_theta':1000000,'type':'default','mrope_section':[16,24,24]}},
                    'vision_config':{'depth':32,'model_type':'qwen2_5_vl_vision'}}
        normalized = compatible_config(original)
        self.assertEqual(normalized['hidden_size'],3584)
        self.assertEqual(normalized['model_type'],'qwen2_5_vl')
        self.assertFalse(normalized['tie_word_embeddings'])
        self.assertEqual(normalized['rope_scaling']['mrope_section'],[16,24,24])
        self.assertIn('text_config',original)
        self.assertEqual(normalized['vision_config']['model_type'],'qwen2_5_vl')
        self.assertEqual(original['vision_config']['model_type'],'qwen2_5_vl_vision')
        self.assertEqual(compatible_config(normalized),normalized)

    def test_teklia_resize_preserves_original(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'page.png'
            Image.new('RGB',(2000,3000),'white').save(path)
            checksum=digest(path)
            result, metadata=inference_image({'path':str(path),'crop_sha256':checksum},
                                             {'max_image_width':1500},temporary,'teklia-4bit')
            with Image.open(result) as image:
                self.assertEqual(image.size,(1500,2250))
            self.assertEqual(digest(path),checksum)
            self.assertEqual(metadata['max_image_width'],1500)

if __name__ == '__main__':
    unittest.main()
