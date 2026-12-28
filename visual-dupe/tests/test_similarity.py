import pytest
from core.similarity import calculate_similarity, calculate_combined_similarity
from core.ranking import calculate_quality_score, rank_group

def test_calculate_similarity_exact():
    h1 = "ffff0000ffff0000"
    h2 = "ffff0000ffff0000"
    sim = calculate_similarity(h1, h2)
    assert sim == 100.0

def test_calculate_similarity_different():
    # Max distance is 64. Each hex character diff can be up to 4 bits difference
    h1 = "0000000000000000"
    h2 = "ffffffffffffffff"
    sim = calculate_similarity(h1, h2)
    assert sim == 0.0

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
