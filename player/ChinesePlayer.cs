using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;

namespace IHaveNoMouthChinese {
    internal sealed class Caption {
        internal int Id;
        internal char Kind;
        internal string Text;
    }

    internal sealed class Seen {
        internal Caption Caption;
        internal int X, Y;
        internal Color Color;
        internal int Strength;
    }

    internal sealed class ReferenceReader {
        internal const int W = 640, H = 480, TagWidth = 58;
        private readonly int[] values = new int[W * H];
        private readonly int[] contrast = new int[W];
        private readonly byte[] pixels = new byte[W * H * 4];
        private readonly Dictionary<int, Caption> catalog;
        private static readonly int[] magic = {1,0,1,1,0,0,1,0};
        internal ReferenceReader(string path) {
            catalog = new Dictionary<int, Caption>();
            foreach (string line in File.ReadAllLines(path, Encoding.UTF8)) {
                string[] fields = line.Split(new[]{'\t'},3);
                if (fields.Length != 3 || fields[1].Length != 1) throw new InvalidDataException("中文文本目录损坏。");
                int id = int.Parse(fields[0]);
                catalog.Add(id, new Caption { Id=id, Kind=fields[1][0], Text=fields[2] });
            }
        }

        private static int Checksum(int value) {
            int r = 0x35;
            for (int i=14; i>=0; i--) {
                int t = (r >> 5) ^ (value >> i);
                r = (r << 1) & 63;
                if ((t & 1) != 0) r ^= 0x27;
            }
            return r;
        }

        internal static RectangleF GameArea(int width, int height) {
            float factor = Math.Min(width/(float)W, height/(float)H);
            return new RectangleF((width-W*factor)/2f, (height-H*factor)/2f, W*factor, H*factor);
        }

        internal List<Seen> Find(Bitmap source) {
            RectangleF area = GameArea(source.Width,source.Height);
            using (var small=new Bitmap(W,H,PixelFormat.Format32bppRgb)) {
                using (var g=Graphics.FromImage(small)) {
                    g.InterpolationMode=InterpolationMode.HighQualityBilinear;
                    g.PixelOffsetMode=PixelOffsetMode.Half;
                    g.DrawImage(source,new RectangleF(0,0,W,H),area,GraphicsUnit.Pixel);
                }
                var data=small.LockBits(new Rectangle(0,0,W,H),ImageLockMode.ReadOnly,PixelFormat.Format32bppRgb);
                try { Marshal.Copy(data.Scan0,pixels,0,pixels.Length); }
                finally { small.UnlockBits(data); }
            }
            for(int i=0;i<values.Length;i++) {
                int k=i*4;
                values[i]=pixels[k]+pixels[k+1]+pixels[k+2];
            }
            var seen=new List<Seen>();
            for(int y=2;y<H-8;y++) {
                int baseRow=y*W;
                for(int x=0;x<W;x++) {
                    int p=baseRow+x;
                    contrast[x]=values[p]+values[p+W]-values[p+4*W]-values[p+5*W];
                }
                for(int x=0;x<=W-TagWidth;x++) {
                    int start=x+1;
                    int sign=contrast[start]>=0?1:-1;
                    if (sign*contrast[start]<36 || sign*contrast[start+2]>-36 || sign*contrast[start+4]<36) continue;
                    bool match=true;
                    for(int k=3;k<8;k++)
                        if(sign*(magic[k]==1?contrast[start+2*k]:-contrast[start+2*k])<34) {match=false;break;}
                    if(!match) continue;
                    int word=0;
                    for(int k=0;k<21;k++) {
                        int v=sign*contrast[start+16+2*k];
                        if(Math.Abs(v)<26) {match=false;break;}
                        word=(word<<1)|(v>0?1:0);
                    }
                    if(!match) continue;
                    int id=word>>6;
                    Caption caption;
                    if((word&63)!=Checksum(id) || !catalog.TryGetValue(id,out caption)) continue;
                    int on=0,sep=0,red=0,green=0,blue=0;
                    for(int k=1;k<TagWidth;k+=3) {
                        int a=(y-2)*W+x+k, b=(y+7)*W+x+k;
                        on+=values[a]+values[b];
                        sep+=values[(y+3)*W+x+k]*2;
                        int c=(values[a]>values[b]?a:b)*4;
                        blue+=pixels[c];green+=pixels[c+1];red+=pixels[c+2];
                    }
                    if(sign*(on-sep)<19*25) continue;
                    Seen duplicate=null;
                    // A single tag cannot display two different IDs. Resampling
                    // can also yield a weaker valid ID at almost the same spot.
                    foreach(Seen h in seen)
                        if(Math.Abs(x-h.X)<5 && Math.Abs(y-2-h.Y)<10) {duplicate=h;break;}
                    // A vertically shifted, inverted read can pass the same ID
                    // check. Rank candidates by both full three-row data bands.
                    // This keeps option baselines stable at fractional scales.
                    int strength=0;
                    for(int k=0;k<TagWidth;k+=2) {
                        int p=baseRow+start+k;
                        strength+=Math.Abs(contrast[start+k]+values[p+2*W]-values[p+6*W]);
                    }
                    if(duplicate==null || duplicate.Strength<strength) {
                        int maximum=Math.Max(red,Math.Max(green,blue));
                        Color color=Color.FromArgb(Math.Min(255,60+195*red/Math.Max(1,maximum)),
                            Math.Min(255,60+195*green/Math.Max(1,maximum)),Math.Min(255,60+195*blue/Math.Max(1,maximum)));
                        if(duplicate==null) {duplicate=new Seen();seen.Add(duplicate);}
                        duplicate.Caption=caption;duplicate.X=x;duplicate.Y=y-2;
                        duplicate.Color=color;duplicate.Strength=strength;
                    }
                    x+=TagWidth-2;
                }
            }
            return seen;
        }
    }

    internal static class Layout {
        private sealed class Line {
            internal string Text;
            internal char Kind;
            internal int X,Y,Right;
            internal Color Color;
        }
        internal static void Draw(Graphics g, int width, int height, List<Seen> seen) {
            RectangleF area=ReferenceReader.GameArea(width,height);
            float s=area.Width/ReferenceReader.W;
            var lines=new List<Line>();
            // Attached labels may be detected a scanline apart, in reverse order.
            var ordered=new List<Seen>(seen);
            ordered.Sort((a,b)=>a.X.CompareTo(b.X));
            foreach(Seen item in ordered) {
                Line previous=null;
                if(item.Caption.Kind=='L')
                    foreach(Line line in lines)
                        if(line.Kind=='L' && Math.Abs(line.Y-item.Y)<4 && Math.Abs(item.X-line.Right)<18) previous=line;
                if(previous!=null) {
                    previous.Right=item.X+ReferenceReader.TagWidth;
                    previous.Text+=" "+item.Caption.Text;
                } else lines.Add(new Line{Text=item.Caption.Text,Kind=item.Caption.Kind,X=item.X,Y=item.Y,
                                         Right=item.X+ReferenceReader.TagWidth,Color=item.Color});
            }
            g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
            using(var panel=new SolidBrush(Color.FromArgb(23,21,21)))
            using(var stroke=new Pen(Color.FromArgb(102,91,67),Math.Max(1,s*.7f)))
            using(var format=new StringFormat(StringFormat.GenericDefault)) {
                format.Alignment=StringAlignment.Center;
                format.LineAlignment=StringAlignment.Center;
                format.Trimming=StringTrimming.None;
                var choices=lines.FindAll(line=>line.Kind=='S' && line.Y>328 && line.X<260);
                choices.Sort((a,b)=>a.Y.CompareTo(b.Y));
                if(choices.Count!=0) DrawChoices(g,area,s,choices,panel);
                foreach(Line line in lines) {
                    if(choices.Contains(line))continue;
                    bool profile=line.Kind=='P';
                    bool choice=line.Kind=='S' && line.Y>323;
                    float fontPx=(profile?15f:choice?13f:line.Kind=='L'?13f:16f)*s;
                    float maxW=(profile?260f:choice?445f:600f)*s;
                    float left=area.Left+s*7;
                    float right=area.Right-s*7;
                    float center=area.Left+s*(line.X+line.Right)/2;
                    float anchorY=area.Top+s*line.Y;
                    using(var font=new Font("Microsoft YaHei UI",Math.Max(9,fontPx),FontStyle.Regular,GraphicsUnit.Pixel)) {
                        float one=g.MeasureString(line.Text,font,100000,format).Width+12*s;
                        float boxW=Math.Max((line.Right-line.X+6)*s,Math.Min(maxW,one));
                        float boxH=Math.Max(15*s,g.MeasureString(line.Text,font,Math.Max(12,(int)(boxW-8*s)),format).Height+4*s);
                        float x=Math.Max(left,Math.Min(right-boxW,center-boxW/2));
                        float y=Math.Max(area.Top+2*s,Math.Min(area.Bottom-boxH-2*s,anchorY-2*s));
                        if(profile) y=Math.Max(area.Top+3*s,Math.Min(y,anchorY+12*s-boxH/2));
                        var rect=new RectangleF(x,y,boxW,boxH);
                        g.FillRectangle(panel,rect);g.DrawRectangle(stroke,x,y,boxW,boxH);
                        using(var ink=new SolidBrush(profile?Color.FromArgb(245,233,197):line.Color)) {
                            g.DrawString(line.Text,font,ink,new RectangleF(x+3*s,y,boxW-6*s,boxH),format);
                        }
                    }
                }
            }
        }

        private static void DrawChoices(Graphics g,RectangleF area,float s,List<Line> choices,SolidBrush panel) {
            var verbose=new List<string>();
            using(var format=new StringFormat(StringFormat.GenericTypographic))
            using(var rowfont=new Font("Microsoft YaHei UI",Math.Max(8,10.5f*s),GraphicsUnit.Pixel)) {
                format.FormatFlags=StringFormatFlags.NoWrap;
                format.Trimming=StringTrimming.EllipsisCharacter;
                format.LineAlignment=StringAlignment.Center;
                for(int i=0;i<choices.Count;i++) {
                    var line=choices[i];
                    float x=area.Left+(line.X-3)*s;
                    float y=area.Top+(line.Y-1)*s;
                    float w=Math.Max(100*s,area.Left+600*s-x);
                    float h=13*s;
                    if(i+1<choices.Count)h=Math.Min(h,Math.Max(9*s,(choices[i+1].Y-line.Y)*s));
                    string text=(i+1)+". "+line.Text;
                    if(g.MeasureString(text,rowfont).Width>w)verbose.Add(text);
                    g.FillRectangle(panel,x,y,w,h);
                    using(var ink=new SolidBrush(line.Color))
                        g.DrawString(text,rowfont,ink,new RectangleF(x+2*s,y,w-4*s,h),format);
                }
            }
            if(verbose.Count==0)return;
            string full=String.Join(Environment.NewLine,verbose);
            using(var font=new Font("Microsoft YaHei UI",14*s,GraphicsUnit.Pixel))
            using(var ink=new SolidBrush(Color.Ivory)) {
                float w=570*s;
                float h=g.MeasureString(full,font,(int)(w-12*s)).Height+9*s;
                float x=area.Left+(area.Width-w)/2, y=Math.Max(area.Top+4*s,area.Top+295*s-h);
                g.FillRectangle(panel,x,y,w,h);
                g.DrawString(full,font,ink,new RectangleF(x+6*s,y+4*s,w-12*s,h));
            }
        }
    }

    internal sealed class Overlay : Form {
        [StructLayout(LayoutKind.Sequential)]
        private struct Rect { public int Left,Top,Right,Bottom; }
        [DllImport("user32.dll")] private static extern bool GetClientRect(IntPtr hwnd,out Rect rect);
        [DllImport("user32.dll")] private static extern bool ClientToScreen(IntPtr hwnd,ref Point point);
        [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hwnd);
        [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
        private delegate bool WindowVisitor(IntPtr hwnd,IntPtr data);
        [DllImport("user32.dll")] private static extern bool EnumWindows(WindowVisitor visitor,IntPtr data);
        [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
        [DllImport("user32.dll",CharSet=CharSet.Unicode)] private static extern int GetClassName(IntPtr hwnd,StringBuilder text,int length);
        [DllImport("user32.dll")] private static extern bool IsWindow(IntPtr hwnd);
        [DllImport("user32.dll")] private static extern bool PrintWindow(IntPtr hwnd,IntPtr dc,uint flags);
        [DllImport("user32.dll")] private static extern bool SetWindowPos(IntPtr hwnd,IntPtr after,int x,int y,int w,int h,uint flags);
        private static readonly Color ClearColor=Color.FromArgb(255,0,255);
        private readonly ReferenceReader reader;
        private readonly Process game;
        private readonly Timer clock=new Timer();
        private List<Seen> seen=new List<Seen>();
        private Bitmap frame;
        private Size latestSize;
        private bool closing;
        private IntPtr window;

        internal Overlay(ReferenceReader source,Process target) {
            reader=source;game=target;
            FormBorderStyle=FormBorderStyle.None;ShowInTaskbar=false;StartPosition=FormStartPosition.Manual;
            BackColor=ClearColor;TransparencyKey=ClearColor;Location=new Point(-8000,-8000);Size=new Size(1,1);
            TopMost=true;
            SetStyle(ControlStyles.UserPaint|ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer,true);
            clock.Interval=100;clock.Tick+=UpdateWindow;clock.Start();
        }
        protected override bool ShowWithoutActivation {get{return true;}}
        protected override CreateParams CreateParams {
            get {var cp=base.CreateParams;cp.ExStyle|=0x08000000|0x20|0x80|0x80000;return cp;}
        }
        protected override void WndProc(ref Message m) {
            if(m.Msg==0x84) {m.Result=new IntPtr(-1);return;}
            if(m.Msg==0x21) {m.Result=new IntPtr(3);return;}
            base.WndProc(ref m);
        }
        private void Conceal() {
            if(Visible) Hide();
            seen.Clear();
        }
        private void UpdateWindow(object sender,EventArgs e) {
            if(closing)return;
            if(game.HasExited) {closing=true;Close();return;}
            if(window==IntPtr.Zero || !IsWindow(window)) {
                window=IntPtr.Zero;
                EnumWindows(delegate(IntPtr item,IntPtr arg) {
                    uint pid;GetWindowThreadProcessId(item,out pid);
                    if(pid!=game.Id)return true;
                    var name=new StringBuilder(100);
                    GetClassName(item,name,name.Capacity);
                    if(name.ToString()!="UnityWndClass")return true;
                    window=item;return false;
                },IntPtr.Zero);
            }
            IntPtr hwnd=window, active=GetForegroundWindow();
            // A private, non-input desktop has no foreground window. On an
            // interactive desktop the overlay is hidden as soon as another
            // application is active.
            if(hwnd==IntPtr.Zero || IsIconic(hwnd) || (active!=IntPtr.Zero && active!=hwnd)){Conceal();return;}
            Rect rect;
            if(!GetClientRect(hwnd,out rect) || rect.Right<160 || rect.Bottom<120){Conceal();return;}
            var size=new Size(rect.Right,rect.Bottom);
            if(frame==null || latestSize!=size) {
                if(frame!=null)frame.Dispose();
                frame=new Bitmap(size.Width,size.Height,PixelFormat.Format32bppRgb);latestSize=size;
            }
            using(var image=Graphics.FromImage(frame)) {
                IntPtr dc=image.GetHdc();
                bool captured;
                try {captured=PrintWindow(hwnd,dc,3);} finally {image.ReleaseHdc(dc);}
                if(!captured){Conceal();return;}
            }
            seen=reader.Find(frame);
            if(seen.Count==0){Conceal();return;}
            var xy=new Point(0,0);
            if(!ClientToScreen(hwnd,ref xy)){Conceal();return;}
            if(!Visible) Show();
            SetWindowPos(Handle,new IntPtr(-1),xy.X,xy.Y,size.Width,size.Height,0x10);
            Invalidate();
        }
        protected override void OnPaint(PaintEventArgs e) {
            e.Graphics.Clear(ClearColor);
            IHaveNoMouthChinese.Layout.Draw(e.Graphics,ClientSize.Width,ClientSize.Height,seen);
        }
        protected override void Dispose(bool disposing) {
            if(disposing){clock.Dispose();if(frame!=null)frame.Dispose();game.Dispose();}
            base.Dispose(disposing);
        }
    }

    internal static class Program {
        [DllImport("user32.dll")] private static extern bool SetProcessDPIAware();
        [STAThread]
        private static int Main(string[] args) {
            SetProcessDPIAware();
            try {
                if(args.Length==4 && args[0]=="--preview") {
                    var reader=new ReferenceReader(args[1]);
                    using(var frame=new Bitmap(args[2])) {
                        List<Seen> markers=reader.Find(frame);
                        using(var graphics=Graphics.FromImage(frame)) Layout.Draw(graphics,frame.Width,frame.Height,markers);
                        frame.Save(args[3],ImageFormat.Png);
                        File.WriteAllText(args[3]+".txt",String.Join(Environment.NewLine,
                            markers.ConvertAll(m=>m.Caption.Id+" "+m.X+","+m.Y+" "+m.Caption.Text)),new UTF8Encoding(false));
                        return markers.Count>0?0:2;
                    }
                }
                bool attachOnly=args.Length==3 && args[2]=="--attach-only";
                if(args.Length!=2 && !attachOnly) throw new ArgumentException("请使用随补丁附带的中文启动脚本。");
                var db=new ReferenceReader(args[0]);
                string exe=Path.GetFullPath(args[1]);
                if(!File.Exists(exe))throw new FileNotFoundException("找不到决定版游戏。",exe);
                string key;
                using(var hash=SHA256.Create())
                    key=BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(exe.ToUpperInvariant()))).Replace("-","");
                bool first;
                using(var guard=new System.Threading.Mutex(true,"Local\\IhnmZhPlayer-"+key,out first)) {
                if(!first)return 0;
                Process target=null;
                foreach(var game in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(exe))) {
                    try {
                        if(String.Equals(Path.GetFullPath(game.MainModule.FileName),exe,StringComparison.OrdinalIgnoreCase)) {
                            target=game;break;
                        }
                    } catch(System.ComponentModel.Win32Exception) {}
                    game.Dispose();
                }
                if(target==null && attachOnly)return 3;
                if(target==null) target=Process.Start(new ProcessStartInfo(exe) {WorkingDirectory=Path.GetDirectoryName(exe),UseShellExecute=false});
                if(target==null)throw new InvalidOperationException("游戏没有启动。");
                Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
                using(var overlay=new Overlay(db,target)) Application.Run(overlay);
                guard.ReleaseMutex();
                }
                return 0;
            } catch(Exception ex) {
                if(args.Length>0 && args[0]=="--preview"){Console.Error.WriteLine(ex.Message);return 1;}
                MessageBox.Show(ex.Message,"无声狂啸 · 中文游玩",MessageBoxButtons.OK,MessageBoxIcon.Error);
                return 1;
            }
        }
    }
}
