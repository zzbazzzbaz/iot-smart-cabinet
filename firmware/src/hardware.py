"""硬件抽象层：按引脚映射表管理各柜格的压力传感器（ADC）与门锁舵机（PWM）。"""

from machine import ADC, PWM, Pin

import constants


def angle_to_ns(angle: float) -> int:
    """将舵机目标角度（0°~180°）换算为 50Hz PWM 脉冲宽度（纳秒）。

    标准舵机周期为 20ms（50Hz），高电平脉宽决定转角：
    - 544us（544,000 ns）对应 0°（关锁）
    - 1472us（1,472,000 ns）对应 90°（开锁）
    - 2400us（2,400,000 ns）对应 180°
    """
    pulse_us = 544 + (2400 - 544) * angle / 180.0
    return int(pulse_us * 1000)


class CabinetHardware:
    """智能柜硬件驱动：根据 SLOT_PINS 初始化全部柜格通道并默认归位至关锁状态。"""

    def __init__(self) -> None:
        self.slots: dict[int, dict] = {}
        for slot_no, adc_gpio, servo_gpio in constants.SLOT_PINS:
            # ATTN_11DB 将输入衰减调至 0~3.3V 满量程（默认量程仅 ~1.1V）
            adc = ADC(Pin(adc_gpio), atten=ADC.ATTN_11DB)

            # 舵机驱动固定为 50Hz PWM，上电默认归零（0° 关锁）
            servo = PWM(Pin(servo_gpio), freq=50)
            servo.duty_ns(angle_to_ns(0))

            self.slots[slot_no] = {
                "adc": adc,
                "servo": servo,
                "is_open": False,
            }

    def set_lock(self, slot_no: int, is_open: bool) -> bool:
        """驱动指定柜格舵机转至开锁（90°）或关锁（0°）角度。"""
        slot = self.slots.get(slot_no)
        if not slot:
            return False
        slot["is_open"] = is_open
        slot["servo"].duty_ns(angle_to_ns(90 if is_open else 0))
        return True

    def read_slots(self) -> list[dict]:
        """采集所有已配置柜格的门锁状态与压力读数。"""
        result = []
        for slot_no, _, _ in constants.SLOT_PINS:
            slot = self.slots[slot_no]
            # 读取 12 位 ADC 原始值（0~4095），按标定上限线性换算为克数
            raw = slot["adc"].read()
            grams = round(raw * constants.MAX_GRAMS / constants.ADC_MAX, 1)
            result.append(
                {
                    "slot_no": slot_no,
                    "is_open": slot["is_open"],
                    "pressure_raw": raw,
                    "pressure_grams": grams,
                }
            )
        return result
