using System;
using System.ComponentModel;
using System.Runtime.InteropServices;

public static class NexusKeyboard
{
    [StructLayout(LayoutKind.Sequential)]
    private struct Input { public uint Type; public InputData Data; }
    [StructLayout(LayoutKind.Explicit)]
    private struct InputData
    {
        [FieldOffset(0)] public KeyboardInput Keyboard;
        [FieldOffset(0)] public MouseInput Alignment;
    }
    [StructLayout(LayoutKind.Sequential)]
    private struct KeyboardInput
    {
        public ushort Key, Scan;
        public uint Flags, Time;
        public IntPtr Extra;
    }
    [StructLayout(LayoutKind.Sequential)]
    private struct MouseInput
    {
        public int X, Y;
        public uint Data, Flags, Time;
        public IntPtr Extra;
    }
    [DllImport("user32.dll")]
    public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")]
    private static extern short GetAsyncKeyState(int key);
    [DllImport("user32.dll", SetLastError = true)]
    private static extern uint SendInput(uint count, Input[] inputs, int size);

    public static void Send(IntPtr expectedWindow, string text, bool enter)
    {
        foreach (int modifier in new[] { 16, 17, 18, 91, 92 })
            if (GetAsyncKeyState(modifier) < 0)
                throw new InvalidOperationException("Release modifier keys before using keyboard fallback.");
        var inputs = new Input[(enter ? 1 : text.Length) * 2];
        for (int index = 0; index < inputs.Length; index++)
        {
            inputs[index].Type = 1;
            inputs[index].Data.Keyboard = new KeyboardInput {
                Key = (ushort)(enter ? 13 : 0),
                Scan = (ushort)(enter ? 0 : text[index / 2]),
                Flags = (uint)((enter ? 0 : 4) | (index % 2 == 0 ? 0 : 2))
            };
        }
        if (GetForegroundWindow() != expectedWindow)
            throw new InvalidOperationException("Target window lost foreground focus.");
        if (SendInput((uint)inputs.Length, inputs, Marshal.SizeOf(typeof(Input))) != inputs.Length)
            throw new Win32Exception("Windows did not accept every input event.");
    }
}
