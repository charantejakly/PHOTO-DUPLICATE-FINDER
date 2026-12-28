from pathlib import Path
from core.similarity import calculate_similarity, calculate_combined_similarity
from core.ranking import calculate_quality_score, rank_group


def test_calculate_similarity_exact():
    h1 = "ffff0000ffff0000"
    h2 = "ffff0000ffff0000"
    assert calculate_similarity(h1, h2) == 100.0


def test_calculate_similarity_different():
    h1 = "0000000000000000"
    h2 = "ffffffffffffffff"
    assert calculate_similarity(h1, h2) == 0.0


def test_calculate_similarity_invalid_and_combined():
    assert calculate_similarity("", "ffff0000ffff0000") == 0.0
    assert calculate_similarity("not_hex", "ffff0000ffff0000") == 0.0
    h0 = "0000000000000000"
    h1 = "00000000000000ff"  # 8/64 diff -> 87.5%
    assert calculate_combined_similarity(h0, h1, h0, h1, h0, h1) == 87.5
    assert calculate_combined_similarity(h0, h1, h0, h0) == (87.5 * 0.60) + (100.0 * 0.40)

def test_calculate_quality_score():
    record1 = {
        'width': 3840,
        'height': 2160,
        'file_size': 5000000,
        'format': 'PNG'
    }
    score1 = calculate_quality_score(record1)
    
    record2 = {
        'width': 1920,
        'height': 1080,
        'file_size': 1000000,
        'format': 'JPEG'
    }
    score2 = calculate_quality_score(record2)
    
    # 4K PNG should score much higher than 1080p JPEG
    assert score1 > score2

def test_rank_group():
    r1 = {'filepath': 'A.jpg', 'width': 1000, 'height': 1000, 'file_size': 500000, 'format': 'JPEG'}
    r2 = {'filepath': 'B.png', 'width': 2000, 'height': 2000, 'file_size': 1500000, 'format': 'PNG'}
    r3 = {'filepath': 'C.jpg', 'width': 800, 'height': 800, 'file_size': 300000, 'format': 'JPEG'}
    
    best, others = rank_group([r1, r2, r3])
    
    assert best['filepath'] == 'B.png'
    assert len(others) == 2
    assert r1 in others
    assert r3 in others
