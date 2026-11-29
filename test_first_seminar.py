"""Tests for VideoCoding-PolJulia, Seminar 1.
Run: python -m pytest -v test_first_seminar.py
Known improvements are marked xfail (expected failure). Remove the marks
once the corresponding fixes have been implemented.
"""
import importlib.util
from pathlib import Path
from unittest.mock import patch
import shutil

import cv2
import numpy as np
import pytest


@pytest.fixture(scope='module')
def seminar(tmp_path_factory):
    """Import the original module without touching its image files or FFmpeg.

    The current source executes demonstrations at import time. Mock only those
    external operations during import, leaving the actual functions unchanged.
    """
    path = Path(__file__).resolve().with_name('first_seminar.py')
    spec = importlib.util.spec_from_file_location('first_seminar', path)
    module = importlib.util.module_from_spec(spec)
    sample = np.full((32, 32, 3), 128, dtype=np.uint8)
    with patch('cv2.imread', return_value=sample), \
         patch('cv2.imwrite', return_value=True), \
         patch('subprocess.run'), patch('pathlib.Path.mkdir'):
        spec.loader.exec_module(module)
    return module


class TestColorTranslator:
    @pytest.mark.parametrize('rgb, expected', [
        ((0, 0, 0), (16, 128, 128)),
        ((255, 255, 255), (235.045, 128, 128)),
        ((255, 0, 0), (81.535, 90.26, 239.945)),
    ])
    def test_rgb_to_yuv(self, seminar, rgb, expected):
        np.testing.assert_allclose(seminar.ColorTranslator.rgb_to_yuv(rgb), expected, atol=0.01)

    def test_yuv_to_rgb(self, seminar):
        np.testing.assert_allclose(seminar.ColorTranslator.yuv_to_rgb((16, 128, 128)), (0, 0, 0))

    @pytest.mark.parametrize('rgb', [(0,0,0), (255,255,255), (255,0,0), (0,255,0), (0,0,255), (222,100,32)])
    def test_roundtrip(self, seminar, rgb):
        c = seminar.ColorTranslator
        np.testing.assert_allclose(c.yuv_to_rgb(c.rgb_to_yuv(rgb)), rgb, atol=1)


class TestBlur:
    # Exercise 3 has no callable function; inspect the actual module results
    # from its synthetic import image.
    def test_chroma_blur_constant(self, seminar):
        np.testing.assert_array_equal(seminar.chroma_result, seminar.image)

    def test_luma_blur_constant(self, seminar):
        np.testing.assert_array_equal(seminar.luma_result, seminar.image)


class TestResize:
    @pytest.mark.parametrize('name,suffix', [('resize',''), ('resize_sws','_sws')])
    def test_command(self, seminar, tmp_path, name, suffix):
        with patch.object(seminar.subprocess, 'run') as run:
            getattr(seminar, name)('input.jpeg', tmp_path, 0.5)
        run.assert_called_once()
        command = run.call_args.args[0]
        assert command[0] == 'ffmpeg'
        assert 'scale=iw*0.5:ih*0.5' in ' '.join(command)
        assert command[-1].endswith(f'resized_0.5{suffix}.jpeg')
        if suffix:
            assert 'lanczos' in ' '.join(command)

    @pytest.mark.skipif(shutil.which('ffmpeg') is None, reason='FFmpeg unavailable')
    @pytest.mark.parametrize('name,suffix', [('resize',''), ('resize_sws','_sws')])
    def test_dimensions(self, seminar, tmp_path, name, suffix):
        path = tmp_path / 'input.jpeg'
        assert cv2.imwrite(str(path), np.full((32,48,3), 128, dtype=np.uint8))
        getattr(seminar, name)(str(path), tmp_path, 0.5)
        result = cv2.imread(str(tmp_path / f'resized_0.5{suffix}.jpeg'))
        assert result is not None
        assert result.shape == (16,24,3)


class TestZigzag:
    def test_order(self, seminar):
        expected = [0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,12,19,26,33,40,48,41,34,27,20,13,6,7,14,21,28,35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63]
        assert seminar.zigzag(np.arange(64).reshape(8,8)) == expected

    def test_constant(self, seminar):
        assert seminar.zigzag(np.full((8,8),5)) == [5]*64

    def test_inverse(self, seminar):
        result = seminar.inverse_zigzag(list(range(64)))
        assert result.shape == (8,8)
        assert (result[0,0], result[0,1], result[1,0], result[7,7]) == (0,1,2,63)

    def test_roundtrip(self, seminar):
        block = np.random.default_rng(42).integers(-100,100,(8,8))
        np.testing.assert_array_equal(seminar.inverse_zigzag(seminar.zigzag(block)), block)


class TestDCT:
    def test_quality_50(self, seminar):
        np.testing.assert_array_equal(seminar.dct.quantization_matrix(50), seminar.dct.JPEG_LUMINANCE)

    def test_quality_100(self, seminar):
        np.testing.assert_array_equal(seminar.dct.quantization_matrix(100), np.ones((8,8)))

    @pytest.mark.parametrize('quality', [1,10,25,50,75,100])
    def test_quantization_range(self, seminar, quality):
        q = seminar.dct.quantization_matrix(quality)
        assert q.shape == (8,8)
        assert np.all((q >= 1) & (q <= 255))

    def test_quality_order(self, seminar):
        assert np.all(seminar.dct.quantization_matrix(10) >= seminar.dct.quantization_matrix(90))

    def test_constant_encode(self, seminar):
        c = seminar.dct.encode(np.full((8,8),150.0), np.ones((8,8)))
        assert c.shape == (8,8)
        # Accept either unshifted or JPEG-level-shifted implementation.
        assert c[0,0] in (1200,176)
        np.testing.assert_allclose(c.ravel()[1:], 0, atol=1e-8)

    def test_constant_decode(self, seminar):
        block = np.full((8,8),150.0)
        q = np.ones((8,8))
        np.testing.assert_allclose(seminar.dct.decode(seminar.dct.encode(block,q),q), block, atol=1e-8)

    def test_random_roundtrip(self, seminar):
        block = np.random.default_rng(42).integers(0,256,(8,8))
        q = np.ones((8,8))
        decoded = seminar.dct.decode(seminar.dct.encode(block,q),q)
        assert np.mean((block-decoded)**2) <= 0.25 + 1e-8

    def test_quality_reconstruction(self, seminar):
        block = np.random.default_rng(42).integers(0,256,(8,8))
        def mse(quality):
            q = seminar.dct.quantization_matrix(quality)
            return np.mean((block-seminar.dct.decode(seminar.dct.encode(block,q),q))**2)
        assert mse(100) <= mse(10)

    @pytest.mark.xfail(reason='Optional JPEG level shifting not yet implemented')
    def test_level_shift(self, seminar):
        np.testing.assert_allclose(seminar.dct.encode(np.full((8,8),128,dtype=np.uint8),np.ones((8,8))),0)


class TestRLE:
    @pytest.mark.parametrize('data,expected', [([],[]), ([5],[5]), ([3,3,3],[[3,3]]), ([1,2,3],[1,2,3]), ([1,1,1,2,3,3,0,0,0],[[1,3],2,[3,2],[0,3]]), ([-2,-2,0],[[-2,2],0]), ([0]*64,[[0,64]])])
    def test_encode(self, seminar, data, expected):
        assert seminar.rle_encode(data) == expected

    @pytest.mark.parametrize('encoded,expected', [([],[]), ([[1,3],2,[0,4]],[1,1,1,2,0,0,0,0]), ([[0,64]],[0]*64)])
    def test_decode(self, seminar, encoded, expected):
        assert seminar.rle_decode(encoded) == expected

    def test_roundtrip(self, seminar):
        data = np.random.default_rng(42).integers(-3,4,1000).tolist()
        assert seminar.rle_decode(seminar.rle_encode(data)) == data


class TestJPEG:
    @pytest.fixture
    def image(self):
        return np.random.default_rng(42).integers(0,256,(32,32,3),dtype=np.uint8)

    def test_encode(self, seminar, image):
        encoded,u,v = seminar.jpeg_encode(image,50)
        assert len(encoded) == 16
        assert u.shape == v.shape == (32,32)
        assert all(len(seminar.rle_decode(b)) == 64 for b in encoded)

    def test_decode(self, seminar, image):
        encoded,u,v = seminar.jpeg_encode(image,50)
        decoded = seminar.jpeg_decode(encoded,u,v,50,image.shape)
        assert decoded.shape == image.shape
        assert decoded.dtype == np.uint8

    @pytest.mark.parametrize('h,w', [(8,8),(16,24),(13,19),(1,1),(7,9),(365,547)])
    def test_padding(self, seminar,h,w):
        image = np.full((h,w,3),128,dtype=np.uint8)
        encoded,u,v = seminar.jpeg_encode(image,50)
        assert len(encoded) == ((h+7)//8)*((w+7)//8)
        assert seminar.jpeg_decode(encoded,u,v,50,image.shape).shape == image.shape

    def test_constant(self, seminar):
        image = np.full((16,16,3),128,dtype=np.uint8)
        encoded,u,v = seminar.jpeg_encode(image,100)
        np.testing.assert_allclose(seminar.jpeg_decode(encoded,u,v,100,image.shape).astype(float),image.astype(float),atol=1)

    def test_high_quality(self, seminar,image):
        encoded,u,v = seminar.jpeg_encode(image,100)
        assert seminar.calculate_psnr(image,seminar.jpeg_decode(encoded,u,v,100,image.shape)) > 25

    @pytest.mark.xfail(reason='Decoder does not yet clip reconstructed pixels')
    def test_clipping(self, seminar):
        image = np.full((8,8,3),128,dtype=np.uint8)
        encoded,u,v = seminar.jpeg_encode(image,50)
        block = np.full((8,8),300.0)
        block[0,0] = -20
        with patch.object(seminar.dct,'decode',return_value=block):
            decoded = seminar.jpeg_decode(encoded,u,v,50,image.shape)
        assert np.all(decoded[0,0] == 0)
        assert np.all(decoded[1,1] == 255)


class TestPSNR:
    def test_identical(self, seminar):
        image = np.zeros((8,8),dtype=np.uint8)
        with np.errstate(divide='ignore'):
            assert np.isposinf(seminar.calculate_psnr(image,image))

    @pytest.mark.parametrize('difference,expected', [(255,0.0),(10,28.1308036)])
    def test_known_difference(self, seminar,difference,expected):
        a = np.zeros((8,8),dtype=np.uint8)
        b = np.full((8,8),difference,dtype=np.uint8)
        assert seminar.calculate_psnr(a,b) == pytest.approx(expected,abs=1e-6)
        assert seminar.calculate_psnr(b,a) == pytest.approx(expected,abs=1e-6)


class TestDWT:
    def test_encode_dimensions(self, seminar):
        subbands,encoded = seminar.dwt.encode(np.ones((8,8)),1)
        assert len(subbands) == 4
        assert all(b.shape == (4,4) for b in subbands)
        ll,(lh,hl,hh) = encoded
        assert all(b.shape == (4,4) for b in (ll,lh,hl,hh))

    def test_constant_encode(self, seminar):
        subbands,_ = seminar.dwt.encode(np.full((8,8),10.0),1)
        np.testing.assert_allclose(subbands[0],20,atol=1e-8)
        np.testing.assert_allclose(subbands[1:],0,atol=1e-8)

    @pytest.mark.parametrize('q',[1,np.ones((4,4))],ids=['scalar','matrix'])
    def test_constant_decode(self, seminar,q):
        block = np.full((8,8),10.0)
        _,encoded = seminar.dwt.encode(block,q)
        decoded = seminar.dwt.decode(encoded,q)
        assert decoded.shape == block.shape
        np.testing.assert_allclose(decoded,block,atol=1e-8)

    def test_random_roundtrip(self, seminar):
        block = np.random.default_rng(42).integers(0,256,(8,8))
        _,encoded = seminar.dwt.encode(block,1)
        assert np.mean((block-seminar.dwt.decode(encoded,1))**2) <= 0.25+1e-8

    def test_quantization_effect(self, seminar):
        block = np.arange(64).reshape(8,8)
        def mse(q):
            _,encoded = seminar.dwt.encode(block,q)
            return np.mean((block-seminar.dwt.decode(encoded,q))**2)
        assert mse(1) <= mse(50)


class TestRecommendedValidation:
    @pytest.mark.xfail(reason='Quality range not validated')
    @pytest.mark.parametrize('quality',[-1,0,101])
    def test_invalid_quality(self, seminar,quality):
        with pytest.raises(ValueError):
            seminar.dct.quantization_matrix(quality)

    @pytest.mark.xfail(reason='PSNR shapes not validated')
    def test_psnr_shape(self, seminar):
        with pytest.raises(ValueError):
            seminar.calculate_psnr(np.zeros((8,8)),np.zeros((1,8)))

    @pytest.mark.xfail(reason='Resize ratio not validated')
    @pytest.mark.parametrize('name',['resize','resize_sws'])
    @pytest.mark.parametrize('ratio',[0,-0.5])
    def test_resize_ratio(self, seminar,tmp_path,name,ratio):
        with patch.object(seminar.subprocess,'run'):
            with pytest.raises(ValueError):
                getattr(seminar,name)('input.jpeg',tmp_path,ratio)

    @pytest.mark.xfail(reason='Zigzag shape not explicitly validated')
    def test_zigzag_shape(self, seminar):
        with pytest.raises(ValueError):
            seminar.zigzag(np.zeros((4,4)))

    def test_inverse_zigzag_length(self, seminar):
        with pytest.raises(ValueError):
            seminar.inverse_zigzag([1,2,3])

    @pytest.mark.xfail(reason='RLE count not validated')
    def test_rle_count(self, seminar):
        with pytest.raises(ValueError):
            seminar.rle_decode([[5,-2]])

    @pytest.mark.xfail(reason='JPEG block count not validated')
    def test_missing_blocks(self, seminar):
        image = np.full((16,16,3),128,dtype=np.uint8)
        encoded,u,v = seminar.jpeg_encode(image,50)
        with pytest.raises(ValueError):
            seminar.jpeg_decode(encoded[:-1],u,v,50,image.shape)

    @pytest.mark.xfail(reason='DWT quantization step not validated')
    def test_dwt_zero_step(self, seminar):
        with np.errstate(divide='ignore',invalid='ignore'):
            with pytest.raises(ValueError):
                seminar.dwt.encode(np.ones((8,8)),0)
