#pragma once
struct SpiStub {
  void begin() {}
  void end() {}
};
inline SpiStub SPI;
