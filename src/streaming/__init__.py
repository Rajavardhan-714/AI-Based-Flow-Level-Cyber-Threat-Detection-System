"""
Streaming Telemetry Ingestion & Real-Time Inference Package (Phase 11)
"""

from src.streaming.feature_normalizer import StreamFeatureNormalizer
from src.streaming.flow_aggregator import FlowAggregator, FlowRecord, FlowState
from src.streaming.log_parser import (
    RawFlowEvent,
    SuricataEveLogParser,
    ZeekConnLogParser,
    create_log_parser,
)
from src.streaming.pcap_reader import BinaryPcapReader, PacketRecord, create_synthetic_pcap
from src.streaming.pipeline import StreamingInferencePipeline, StreamPrediction

__all__ = [
    "BinaryPcapReader",
    "PacketRecord",
    "create_synthetic_pcap",
    "FlowAggregator",
    "FlowRecord",
    "FlowState",
    "RawFlowEvent",
    "ZeekConnLogParser",
    "SuricataEveLogParser",
    "create_log_parser",
    "StreamFeatureNormalizer",
    "StreamingInferencePipeline",
    "StreamPrediction",
]
